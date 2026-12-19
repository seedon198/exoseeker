import json
import os
from pathlib import Path

import numpy as np
import pytest

from exoseeker.store import sha
from experiments import partitions
from experiments.prospective import acquire, audit, methods, run, selection


def test_cohorts_are_disjoint_and_reconstruct():
    design, split = acquire.design()
    assert split == selection.split(design)
    assert sum(len(split[k]) for k in ("calibration", "evaluation")) == 12
    for role, count in [("evaluation", 4), ("calibration", 2)]:
        cases = acquire.cohort(role)
        assert sum(r["kind"] == "planet" for r in cases) == count
        assert sum(r["kind"] == "EB" for r in cases) == count
    for path, digest in audit.PIN_HASHES.items():
        assert sha(path) == digest
    split["evaluation"][0] = split["calibration"][0]
    with pytest.raises(ValueError, match="overlap"):
        partitions.validate(
            split, protocol=selection.formatted(design), require_frozen=True
        )


def test_local_decrements_and_null_support():
    cfg = acquire.design()[0]["diagnostic"]
    t = np.arange(0, 10, 1 / 720)
    # Fixture only. A 1000 ppm isolated decrement per cycle on a linear baseline.
    y = 1 + 0.0001 * t - 0.001 * (np.abs(t % 2 - 1) < 0.04)
    curve = dict(t=t, y=y, e=np.ones_like(t) * 0.0001)
    signal = dict(
        period_d=2.0, duration_h=2.0, depth_percent=2.0, epoch_bjd_tdb=2457000.0
    )
    result = methods.local_secondary(curve, signal, cfg)
    assert len(result["events"]) == 5
    assert result["score"] == pytest.approx(0.05, abs=0.0001)
    short = {k: v[: 6 * 720] for k, v in curve.items()}
    assert methods.local_secondary(short, signal, cfg)["score"] is None
    assert (
        methods.local_secondary(curve, signal | dict(duration_h=12.0), cfg)["score"]
        is None
    )
    one = {**curve, "y": np.where(t > 2.0, 1.0, y)}
    assert methods.local_secondary(one, signal, cfg)["score"] == 0.0


def test_cutoff_uses_only_matched_unflagged_planets():
    design = acquire.design()[0]
    planet = dict(kind="planet", matched=True, before=[], score=0.04)
    others = [
        planet | dict(score=None),
        planet | dict(matched=False, score=0.8),
        planet | dict(before=["other warning"], score=0.5),
        planet | dict(kind="EB", score=0.9),
    ]
    assert methods.calibrate(others, design) == 0.03
    assert methods.calibrate([planet, *others], design) == 0.04
    assert not methods.apply(planet, 0.04)["after"]
    assert methods.apply(planet, 0.03)["after"] == [methods.WARNING]
    assert not methods.apply(others[0], 0.03)["after"]


def test_unresolved_and_unflagged_denominators():
    eb = dict(kind="EB", matched=True, before=[], score=0.05)
    cases = [
        eb,
        eb | dict(matched=False),
        eb | dict(score=None),
        eb | dict(kind="planet"),
    ]
    metrics = methods.summarize([methods.apply(row, 0.03) for row in cases])
    assert metrics["EB"]["after"]["total"] == 3
    assert metrics["EB"]["after"]["n"] == 1
    assert metrics["EB"]["unsupported"]["n"] == 1
    assert metrics["planet"]["before"]["n"] == 1
    assert metrics["planet"]["after"]["n"] == 0


def test_fixed_epoch_limit_and_alias():
    design = acquire.design()[0]
    ref = dict(kind="EB", period_d=2.0, epoch_bjd_tdb=2457000.0)
    signal = dict(
        period_d=1.0,
        sampled_events=[dict(btjd=1), dict(btjd=2), dict(btjd=3)],
        duration_h=5,
    )
    assert methods.match(ref, signal, design)["matched"]
    assert not methods.match(ref | dict(kind="planet"), signal, design)["matched"]
    signal["sampled_events"][-1]["btjd"] += 61 / 1440
    assert not methods.match(ref, signal, design)["matched"]


def test_boundary_rejects_evaluation_refit():
    with pytest.raises(ValueError, match="cannot change"):
        run.run("evaluation", freeze=True)
    with pytest.raises(ValueError, match="disagrees"):
        run.check_boundary(dict(cohort="evaluation"))


def test_acquisition_refuses_oversize_before_read(tmp_path):
    class FakeSession:
        status_code = 200
        headers = {"Content-Length": "2621441"}

        def get(self, *args, **kwargs):
            return self

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    with pytest.raises(OSError, match="Unsafe"):
        acquire.transfer(
            FakeSession(), acquire.cohort("evaluation")[0], tmp_path, 2621440
        )
    assert not list(tmp_path.iterdir())


@pytest.mark.skipif(
    not os.environ.get("EXOSEEKER_PROSPECTIVE"),
    reason="Requires original prospective archive",
)
def test_original_audit_and_independent_replay(tmp_path, monkeypatch):
    folder = Path(os.environ["EXOSEEKER_PROSPECTIVE"])
    check = audit.original(folder)
    assert check["fits_bytes"] == 23532480
    assert len(check["posthoc"]) == 12
    repeat = run.run("evaluation", folder, tmp_path)
    first = json.loads((folder / "report.json").read_bytes())
    assert not repeat["criterion_met"]
    assert repeat["metrics"] == first["metrics"]
    for case in acquire.design()[0]["cases"]:
        name = f"result-{case['tic']}.json"
        old = json.loads((folder / name).read_bytes())
        new = json.loads((tmp_path / name).read_bytes())
        assert all(
            new[key] == old[key] for key in ("signal", "secondary", "product_sha256")
        )

    def forbid(*args, **kwargs):
        pytest.fail("Checkpoint should have been reused")

    monkeypatch.setattr(methods, "measure", forbid)
    assert run.run("evaluation", folder, tmp_path) == repeat
    checkpoint = tmp_path / name
    checkpoint.write_text("{}")
    with pytest.raises(ValueError, match="integrity"):
        run.run("evaluation", folder, tmp_path)
