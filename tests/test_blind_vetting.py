"""Fixtures never enter the worker. Replays require separately pinned controls."""

import json
import os
from pathlib import Path

import numpy as np
import pytest

from exoseeker.store import sha
from experiments.blind import evaluate, evaluate_audit, score


def fixture(n=5):
    centers = np.arange(n, dtype=float) + 0.5
    t = np.arange(0, n, 1 / 720)
    x = (t % 1 - 0.5) * 8
    curve = dict(
        t=t,
        y=1 - 0.01 * np.maximum(0, 1 - abs(x) / 0.75),
        e=np.full_like(t, 0.0001),
    )
    signal = dict(
        period_d=1.0,
        duration_h=3.0,
        depth_percent=1.0,
        sampled_events=[dict(btjd=float(t)) for t in centers],
    )
    return x, curve, signal


def test_bilateral_slope_and_flat_box():
    x, curve, signal = fixture()
    v = score.shape(curve, signal)
    assert v["score"] == pytest.approx(0.315 / 0.675, abs=0.02)
    assert v["bilateral_fraction"] == 1
    assert v["scale"] > 0
    flat = score.shape(curve | dict(y=1 - 0.01 * (abs(x) < 0.5)), signal)
    assert flat["score"] == 0
    assert len(flat["events"]) == 5


def test_insufficient_coverage_cannot_clear_the_host():
    x, curve, signal = fixture()
    # Remove one shoulder entirely on the final two events.
    keep = (curve["t"] < 3) | (x < 0.8)
    few = score.shape({k: v[keep] for k, v in curve.items()}, signal)
    assert len(few["events"]) == 3 and few["score"] is None
    for change in [dict(depth_percent=0), dict(period_d=3 * 3 / 24)]:
        assert score.shape(curve, signal | change)["score"] is None


def test_asymmetry_and_noise_floor():
    x, curve, signal = fixture()
    # A one-sided dip passes the average contrast but fails the bilateral test.
    for n_missing, valid in [(1, True), (2, False)]:
        one_sided = curve["y"].copy()
        one_sided[(x > 0.25) & (x < 0.5) & (curve["t"] < n_missing)] = 0.99
        result = score.shape(curve | dict(y=one_sided), signal)
        assert result["coherent"] == valid
        assert (result["score"] > 0) == valid
    noisy = score.shape(curve | dict(e=curve["e"] * 1000), signal)
    assert noisy["bilateral_fraction"] == 1 and noisy["score"] == 0


def row(tic, kind="planet", value=0.4, matched=True, flags=()):
    return dict(tic=tic, kind=kind, score=value, matched=matched, before=list(flags))


def test_fixed_cutoff_ignores_eb_misses_and_unsupported():
    others = [
        row(3, "EB", 0.9),
        row(4, value=None),
        row(5, value=2, matched=False),
        row(6, value=0.7, flags=["prior"]),
    ]
    assert score.boundary(others) == dict(cutoff=0.35, contributing_tics=[])
    assert score.boundary([row(1), row(2, value=0), *others]) == dict(
        cutoff=0.4, contributing_tics=[1, 2]
    )


def test_fixed_matched_denominators_and_strict_threshold():
    frozen = score.boundary([row(1), row(2)])
    rows = [
        row(3, "EB", 0.6),
        row(4, "EB", 0.7, matched=False),
        row(5, "EB", None),
        row(6, "EB", 0.9, flags=["original"]),
        row(7),
        row(8, value=None),
    ]
    report = score.compare(rows, frozen, evaluation=True)
    assert report["criterion_met"]
    assert report["cases"][4]["after"] == []  # Exactly on cutoff.
    assert report["cases"][3]["after"] == ["original", score.WARNING]
    m = report["metrics"]["EB"]
    assert m["new_warnings"]["total"] == 4 and m["new_warnings"]["n"] == 1
    assert m["after"]["n"] == 2 and m["before"]["n"] == 1
    assert m["unresolved"]["n"] == m["unsupported"]["n"] == 1
    lo, hi = m["new_warnings"]["wilson95"]
    assert lo < 0.25 < hi
    with pytest.raises(ValueError, match="Duplicate"):
        score.compare(rows + [row(7)], frozen, evaluation=True)


@pytest.mark.parametrize(
    "reason",
    ["binary_gain", "no_planet_harm", "calibration_support", "evaluation_support"],
)
def test_each_safety_and_gain_requirement_is_binding(reason):
    frozen = score.boundary(
        [row(1)] if reason == "calibration_support" else [row(1), row(2)]
    )
    rows = [
        row(3, "EB", 0.6, matched=reason != "binary_gain"),
        row(4, value=0.5 if reason == "no_planet_harm" else 0.2),
        row(5, value=None),
    ]
    if reason == "evaluation_support":
        rows.append(row(6, flags=["initial"]))
    report = score.compare(rows, frozen, evaluation=True)
    assert not report["criterion_met"]
    assert [k for k, v in report["checks"].items() if not v] == [reason]


def test_freeze_is_calibration_only_and_bound_to_recipe(tmp_path, monkeypatch):
    assert sha(evaluate.PROTOCOL) == evaluate.PROTOCOL_HASH
    with pytest.raises(ValueError, match="Only calibration"):
        evaluate.run("evaluation", freeze=True)
    with pytest.raises(ValueError, match="requires calibration"):
        evaluate.decision(dict(cohort="evaluation"))
    report = dict(cohort="calibration", shape_sha256="f" * 64, cases=[row(1), row(2)])
    boundary = evaluate.decision(report)
    target = tmp_path / "fake_cutoff.json"
    target.write_text(json.dumps(boundary))
    monkeypatch.setattr(evaluate, "CUTOFF", target)
    assert evaluate.frozen_boundary(report)["cutoff"] == 0.4
    with pytest.raises(ValueError, match="disagrees"):
        evaluate.frozen_boundary(report | dict(shape_sha256="b" * 64))
    with pytest.raises(ValueError, match="disagrees"):
        evaluate.frozen_boundary(report | dict(cases=[row(1)]))


def test_measurement_refuses_label_or_path(tmp_path):
    info = dict(tic=1, sector=1, product="curve.fits")
    for altered in [info | dict(kind="planet"), info | dict(product="../bad.fits")]:
        with pytest.raises(ValueError, match="identity"):
            evaluate.record(tmp_path, tmp_path, {}, altered, "a" * 64)


def test_checked_original_files_and_changed_copy(tmp_path):
    for path, digest in evaluate_audit.PIN_HASHES.items():
        assert evaluate_audit.checked_json(path, digest)
    fake = tmp_path / "result.json"
    fake.write_text("{}")
    digest = sha(fake)
    copy = tmp_path / "link.json"
    copy.symlink_to(fake)
    with pytest.raises(ValueError, match="Changed"):
        evaluate_audit.checked_json(copy, digest)
    fake.write_text("{ }")
    with pytest.raises(ValueError, match="Changed"):
        evaluate_audit.checked_json(fake, digest)


@pytest.mark.skipif(
    not os.environ.get("EXOSEEKER_BLIND"), reason="Requires frozen primary-shape inputs"
)
def test_replay_exact_scientific_records_and_restart(tmp_path, monkeypatch):
    folder = Path(os.environ["EXOSEEKER_BLIND"])
    audited = evaluate_audit.verify(folder)
    assert audited["measurements"] == 24
    saved = json.loads((folder / "report.json").read_bytes())
    assert audited["metrics"] == saved["metrics"]
    replay = evaluate.run("evaluation", folder, tmp_path)
    for key in ("metrics", "checks", "criterion_met", "cutoff"):
        assert replay[key] == saved[key]
    for path in tmp_path.glob("result-*.json"):
        original = json.loads((folder / path.name).read_bytes())
        rerun = json.loads(path.read_bytes())
        for key in ("signal", "shape", "product_sha256"):
            assert original[key] == rerun[key]
    monkeypatch.setattr(score, "measure", lambda _: pytest.fail("Unexpected repeat"))
    assert replay == evaluate.run("evaluation", folder, tmp_path)
    # Alter only the disposable replay output.
    next(tmp_path.glob("result-*.json")).write_text("{}")
    with pytest.raises(ValueError, match="integrity"):
        evaluate.run("evaluation", folder, tmp_path)
