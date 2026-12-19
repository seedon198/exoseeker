"""Bounded fixtures exercising calibration logic. Never launch the full experiment here."""

import fcntl
import hashlib
from pathlib import Path
from threading import Event

import pytest

with pytest.MonkeyPatch.context() as imports:
    imports.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from experiments.calibration import run as c


def test_plan_distinct_seeds_excludes_other_targets():
    cases = list(c.plan())
    assert len(cases) == len({tuple(p["seed"]) for p in cases}) == 4638
    assert {p["tic"] for p in cases} == {100100827, 402026209}
    assert [p["stage"] for p in cases] == ["calibration"] * 1998 + [
        "evaluation"
    ] * 2000 + ["injection"] * 640
    assert all(p["seed"][0] == 2026121947 for p in cases)
    assert c.D["threshold_descending_rank"] / (c.D["per_host_calibration"] + 1) == 0.05


def test_rank_and_eligibility():
    assert c.threshold(range(1, 1000)) == 950
    assert c.threshold([float("-inf")] * 949 + [8] * 50) == 8
    with pytest.raises(ValueError, match="eligible"):
        c.threshold([float("-inf")] * 950 + [9] * 49)
    peak = dict(
        depth_snr=8, boxes=3, match=True, confounded=False, trigger=True, recovered=True
    )
    results = c.scored(
        dict(masked=peak.copy(), subtracted=peak | dict(boxes=2)),
        dict(masked=8, subtracted=7),
    )
    assert all(not results[a]["recovered"] for a in c.ARMS)
    results = c.scored(
        dict(masked=peak.copy(), subtracted=peak | dict(confounded=True)),
        dict(masked=7, subtracted=7),
    )
    assert results["masked"]["recovered"] and not results["subtracted"]["recovered"]
    assert c.exact(0, 1000)[1] == pytest.approx(1 - 0.025**0.001)
    assert c.exact(1000, 1000)[0] == pytest.approx(0.025**0.001)


@pytest.fixture
def trial(tmp_path, monkeypatch):
    calls = []
    for k, v in dict(
        per_host_calibration=3,
        per_host_evaluation=2,
        per_host_per_cell_injections=1,
        threshold_descending_rank=1,
    ).items():
        monkeypatch.setitem(c.D, k, v)
    for k, v in dict(CAL=6, EVAL=10, TOTAL=26).items():
        monkeypatch.setattr(c, k, v)
    monkeypatch.setattr(
        c.pt, "load_inputs", lambda _: ([], {t: [] for t in c.D["hosts"]})
    )
    monkeypatch.setattr(c.pt, "process", lambda _: ({}, [], []))
    monkeypatch.setattr(c, "guard", lambda *_: None)

    def fake(case, series, clean, baseline):
        calls.append(case)
        x = case.get("draw", 0) + (1 if case.get("stage") == "calibration" else 3)
        base = dict(depth_snr=x, boxes=4, trigger=False)
        if case["kind"] == "injection":
            assert baseline and baseline["masked"]["depth_snr"] == 3
            base.update(
                depth_snr=4,
                observable=3,
                period_alias=None,
                match=True,
                confounded=False,
                recovered=False,
            )
            return dict(
                masked=base.copy(),
                subtracted=base | dict(boxes=2),
                overlapping_centers=1,
            )
        return {a: base.copy() for a in c.ARMS}

    monkeypatch.setattr(c.pt, "evaluate", fake)
    output = tmp_path / "experiment"

    def launch(steps=26, stop=None):
        return c.run(tmp_path / "store/objects", output, steps, stop or Event())

    return launch, output, calls


def test_partial_resume_freeze_and_complete(trial):
    launch, out, calls = trial
    assert launch(4) == 4
    s = c.checked(out / "summary.json")
    assert s["completed"] == 4 and s["thresholds"] is None
    folder = out / s["recipe"]
    assert not (folder / "freeze.json").exists()
    assert launch(2) == 2
    frozen = c.checked(folder / "freeze.json")
    assert frozen["thresholds"]["100100827"]["masked"] == 3.0
    # Simulate crash after committing the trial but before publishing the summary.
    c.pt.write(out / "summary.json", s, replace=True)
    assert launch(4) == 4
    evaluation = c.checked(out / "summary.json")
    assert evaluation["evaluation"] == 4 and evaluation["baseline_sha256"] is None
    assert evaluation["triggers"] == dict(masked=2, subtracted=2)
    assert launch() == 16 and launch() == 0
    assert len(calls) == 28
    final = c.checked(folder / "final.json")
    assert final["summary"] == c.checked(out / "summary.json")
    assert final["summary"]["stage"] == "complete"
    assert final["freeze_sha256"] == frozen["sha256"]
    assert final["baseline_sha256"] == c.checked(folder / "baseline.json")["sha256"]
    assert final["analysis"]["pooled"]["masked"] == 16
    assert final["analysis"]["pooled"]["subtracted"] == 0
    paths = sorted((folder / "trials").glob("*.json"))
    assert (
        final["prefix_sha256"]
        == hashlib.sha256(
            b"".join(bytes.fromhex(p.stem[5:]) for p in paths)
        ).hexdigest()
    )
    assert c.checked(folder / "final.json") == final


def test_pause_lock_and_stop_boundary(trial, monkeypatch):
    launch, out, calls = trial
    stop = Event()
    original = c.pt.evaluate

    def stop_now(*args):
        stop.set()
        return original(*args)

    monkeypatch.setattr(c.pt, "evaluate", stop_now)
    assert launch(stop=stop) == 1 and len(calls) == 1
    assert launch(stop=stop) == 0
    (out / "PAUSE").touch()
    assert launch() == 0
    (out / "PAUSE").unlink()
    with (out / "calibration.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(BlockingIOError):
            launch(1)
    assert launch(1) == 1
    assert len(calls) == 2


@pytest.mark.parametrize(
    "corrupt", ["trial", "summary", "freeze", "baseline", "missing"]
)
def test_damage_blocks_dependent_reuse(trial, corrupt):
    launch, out, calls = trial
    assert launch(11) == 11
    s = c.checked(out / "summary.json")
    root = out / s["recipe"]
    path = next((root / "trials").glob("*.json"))
    if corrupt == "missing":
        path.unlink()
    else:
        if corrupt == "summary":
            path = out / "summary.json"
        elif corrupt != "trial":
            path = root / (corrupt + ".json")
        path.write_text("{}")
    before = len(calls)
    with pytest.raises(ValueError):
        launch()
    assert len(calls) == before


def test_limits(tmp_path, monkeypatch):
    with pytest.raises(c.BudgetError, match="Output"):
        c.guard(tmp_path, 128 * 2**20)
    with pytest.raises(ValueError, match="outside"):
        c.run(tmp_path / "objects", tmp_path / "bad", 1, Event())
