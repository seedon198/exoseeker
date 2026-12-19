"""Synthetic fixtures and pinned controls remain isolated from all discovery tables."""

import fcntl
import io
import json
import math
import os
import time
import zipfile
from pathlib import Path

import numpy as np
import pytest

with pytest.MonkeyPatch.context() as imports:
    imports.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from experiments import paired_trials as pt
    from experiments.paired import report


def test_fixed_draws_independent_repeatability_and_geometry():
    cases = list(pt.plan())
    injections = [c for c in cases if c["kind"] == "injection"]
    assert len(cases) == 100 and len(injections) == 80
    assert len({tuple(c["seed"]) for c in cases if "seed" in c}) == 96
    for case in injections:
        meta = dict(TSTART=1400.0, logg_cgs=4.5, RADIUS=0.95)
        truth = pt.draw(case, meta)
        assert truth == pt.draw(case, meta)
        assert case["period"][0] <= truth["period_d"] < case["period"][1]
        assert 1400 <= truth["epoch_btjd"] < 1400 + truth["period_d"]
        assert 0 <= truth["impact"] <= 0.8
        assert math.cos(math.radians(truth["inclination_deg"])) * truth[
            "a_over_r"
        ] == pytest.approx(truth["impact"])
        assert 0 < truth["duration_d"] < truth["period_d"] / 2


def test_shifts_use_common_timestamps_and_preserve_gaps():
    t = np.r_[np.arange(10) * 0.25, 5 + np.arange(10) * 0.25]
    series = [({"TSTART": 0}, (t,), None)]
    clean = {
        a: dict(t=v, y=1 + 0.001 * v, e=v + 1)
        for a, v in zip(pt.ARMS, (t[1::2], t), strict=True)
    }
    case = next(c for c in pt.plan() if c["kind"] == "sign")
    data = pt.transformed(case, series, clean)
    assert np.allclose(data["masked"]["y"], data["subtracted"]["y"][1::2])
    for a in pt.ARMS:
        c = clean[a]
        assert np.array_equal(data[a]["t"], c["t"])
        assert np.array_equal(data[a]["e"], c["e"])
        assert np.allclose(abs(data[a]["y"] - 1), abs(c["y"] - 1))
        assert np.array_equal(
            pt.transformed(dict(kind="inverted"), series, clean)[a]["y"], 2 - c["y"]
        )
    assert not np.array_equal(data["subtracted"]["y"], clean["subtracted"]["y"])


def test_threshold_needs_windows_and_timing(monkeypatch):
    t = np.arange(0, 8, 0.005)
    c = dict(t=t, y=np.ones_like(t), e=np.ones_like(t))
    box = dict(period_d=2, transit_time=1, duration=0.08, depth_snr=10.0)
    monkeypatch.setattr(pt.science, "search", lambda *args: box)
    assert pt.strongest(c, 0.005)["trigger"]
    assert not pt.strongest(dict(c, t=t[t < 4]), 0.005)["trigger"]
    box["depth_snr"] = 9.99
    assert not pt.strongest(c, 0.005)["trigger"]
    truth = dict(period_d=2, epoch_btjd=1, duration_d=0.08)
    assert pt.ir.score(t, truth, box, 0.005)["match"]
    assert not pt.ir.score(t, truth, dict(box, transit_time=1.05), 0.005)["match"]
    alternate = pt.ir.score(t, truth, dict(box, period_d=1), 0.005)
    assert alternate["period_alias"] == 0.5 and not alternate["match"]


def test_sample_bounds():
    assert pt.bounds(0, 10)[0] == 0
    assert pt.bounds(1, 10)[1] == 1
    assert pt.bounds(0, 80, True)[0] == pytest.approx(-2 * pt.bounds(0, 80)[1])
    pair = dict(masked=dict(recovered=False), subtracted=dict(recovered=True))
    counts = pt.tally([pair] * 10, True)
    assert counts["difference_bounds"][1] == 1
    assert counts["masked_bounds"][1] == pytest.approx(math.sqrt(math.log(40) / 20))
    assert "masked_bounds" not in pt.tally([pair], False)


def test_damaged_invalid_or_duplicate_checkpoints(tmp_path):
    cases = list(pt.plan())
    one = dict(
        index=0, recipe="a", label=pt.LABEL, completed="now", data=dict(case=cases[0])
    )
    path = tmp_path / (pt.digest(one) + ".json")
    pt.write(path, one)
    assert list(pt.cached(tmp_path, "a", cases)) == [0]
    with pytest.raises(ValueError, match="identity"):
        pt.cached(tmp_path, "b", cases)
    two = dict(one, completed="later")
    pt.write(tmp_path / (pt.digest(two) + ".json"), two)
    with pytest.raises(ValueError, match="identity"):
        pt.cached(tmp_path, "a", cases)
    path.write_bytes(b"damaged")
    with pytest.raises(ValueError, match="Damaged"):
        pt.cached(tmp_path, "a", cases)
    with pytest.raises(ValueError, match="mismatch"):
        pt.write(path, one)


def test_storage_and_lock_guards(tmp_path, monkeypatch):
    root = tmp_path / "store"
    objects = root / "objects"
    with pytest.raises(ValueError, match="live store"):
        pt.run(objects, root / "results")
    out = tmp_path / "experiments"
    out.mkdir()
    with (out / "trials.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with pytest.raises(BlockingIOError):
            pt.run(objects, out)
    with pytest.raises(RuntimeError, match="Time"):
        pt.guard(out, time.monotonic() - 2401)
    from types import SimpleNamespace

    monkeypatch.setattr(
        pt.psutil, "virtual_memory", lambda: SimpleNamespace(percent=98)
    )
    with pytest.raises(RuntimeError, match="memory"):
        pt.guard(out, time.monotonic())
    monkeypatch.setattr(
        pt.psutil, "virtual_memory", lambda: SimpleNamespace(percent=40)
    )
    monkeypatch.setattr(pt.shutil, "disk_usage", lambda _: SimpleNamespace(free=100))
    with pytest.raises(RuntimeError, match="Disk"):
        pt.guard(out, time.monotonic())


def test_resume_missing_and_report_integrity(tmp_path, monkeypatch):
    """Simulate all stage boundaries without entering the scientific data store."""
    out = tmp_path / "test"
    objects = tmp_path / "store/objects"
    calls = []
    monkeypatch.setattr(
        pt, "load_inputs", lambda _: ([], {t: [] for t in pt.CFG["hosts"]})
    )
    monkeypatch.setattr(pt, "process", lambda _: ({}, [], []))
    monkeypatch.setattr(pt, "guard", lambda *_: None)

    def stub(case, *args):
        calls.append(case)
        peak = dict(
            trigger=False,
            boxes=1,
            period_d=3,
            transit_time=0,
            duration=0.1,
            depth=0.001,
            depth_snr=7,
        )
        if case["kind"] != "injection":
            return dict(masked=peak, subtracted=peak)
        r = peak | dict(
            period_alias=None, observable=1, confounded=False, recovered=False
        )
        return dict(masked=r, subtracted=r, overlapping_centers=0)

    monkeypatch.setattr(pt, "evaluate", stub)
    assert pt.run(objects, out, 2) == 2
    with pytest.raises(ValueError, match="Wait"):
        report.verify(out)
    assert pt.run(objects, out) == 98 and calls == list(pt.plan())
    assert pt.run(objects, out) == 0
    s, _, _ = report.verify(out)
    assert s["completed"] == 100 and s["injections"] == 80 and s["controls"] == 20
    assert all(c["n"] == 10 for c in s["cells"])
    png, archive = report.export(out)
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    with zipfile.ZipFile(io.BytesIO(archive.read_bytes())) as z:
        assert z.testzip() is None
        assert len(z.read("trials.csv").splitlines()) == 201
        assert pt.digest(json.loads(z.read("records.json"))) == s["results_sha256"]
    (out / s["recipe"] / (s["checkpoints"][27] + ".json")).unlink()
    assert pt.run(objects, out) == 1 and calls[-1] == list(pt.plan())[27]
    assert report.verify(out)[0]["results_sha256"] == s["results_sha256"]
    (out / "summary.json").write_text(json.dumps(s | dict(masked=1)))
    with pytest.raises(ValueError, match="does not agree"):
        report.verify(out)


@pytest.mark.skipif(
    not os.getenv("EXOSEEKER_TEST_DATA"),
    reason="requires real development control store",
)
def test_three_products_both_arms_and_real_windows():
    inputs, series = pt.load_inputs(Path(os.environ["EXOSEEKER_TEST_DATA"]) / "objects")
    assert [m["SECTOR"] for m in inputs] == [2, 3, 2]
    for tic, groups in series.items():
        case = next(
            c for c in pt.plan() if c["tic"] == tic and c["kind"] == "injection"
        )
        truth = pt.draw(case, groups[0][0])
        curves, factors, counts = pt.process(groups, truth)
        assert min(n[0] for n in counts) >= pt.mc.MIN_DONORS
        mask = np.concatenate([r[2] for r in groups])
        full = curves["subtracted"]
        masked = curves["masked"]
        assert len(factors) == len(full["t"])
        assert factors.min() < 1
        for name in ("t", "flux"):
            np.testing.assert_array_equal(masked[name], full[name][mask])
        assert np.isfinite(masked["e"]).all()
