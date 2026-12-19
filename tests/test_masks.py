"""Isolated phase-subtraction and pairing checks. No worker or production writes."""

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location(
    "mask_comparison",
    Path(__file__).resolve().parents[1] / "experiments/mask_comparison.py",
)
comparison = importlib.util.module_from_spec(spec)
spec.loader.exec_module(comparison)


def test_synchronous_signal_removed_but_unique_dip_survives():
    # A repeated dip at the very phase being subtracted can disappear entirely.
    t = np.arange(80, dtype=float)
    y = np.where((t % 10) == 1, 0.97, 1.0)
    y[42] = 0.99
    before = y.copy()
    curve, n = comparison.subtract(dict(t=t, y=y), 1, 10)
    assert np.array_equal(y, before)
    assert (n == 7).all()
    assert np.allclose(curve["y"][t % 10 == 1], 1)
    assert curve["y"][42] == pytest.approx(0.99)


def test_same_orbit_excluded_and_no_interpolation_over_gaps():
    # Exact phase donors count. Position 42 lacks the 22 sample.
    t = np.delete(np.arange(80, dtype=float), 22)
    y = t.copy()
    result, n = comparison.subtract(dict(t=t, y=y), 1, 10)
    assert n[t == 42].item() == 6
    assert n[t == 43].item() == 7
    # Median of 3,13,23,33,53,63,73 excluding 43 is 33.
    assert result["y"][t == 43].item() == pytest.approx(11)
    assert np.array_equal(result["t"], t)


def test_refuses_undersupported_or_malformed_input():
    with pytest.raises(ValueError, match="donor"):
        comparison.subtract(dict(t=np.arange(20), y=np.ones(20)), 1, 10)
    with pytest.raises(ValueError, match="cadence"):
        comparison.subtract(dict(t=np.array([0, 2, 1]), y=np.ones(3)), 1, 10)


def test_known_event_overlap_requires_observable_center():
    truth = dict(epoch_btjd=0.0, duration_d=0.12, period_d=2.0)
    known = dict(epoch_bjd_tdb=2457000.0, duration_h=2.0, period_d=4.0)
    t = np.arange(-0.2, 4.21, 0.01)
    # Primary, approximate secondary, primary at 0, 2, 4.
    assert comparison.known_overlap(t, truth, 0.01, known) == 3
    missing_after = t[(t < 2.04) | (t > 2.13)]
    assert comparison.known_overlap(missing_after, truth, 0.01, known) == 2
    assert comparison.known_overlap(t, truth | {"epoch_btjd": 0.1}, 0.01, known) == 0


def test_pairing_guard_and_immutable_output(tmp_path):
    expected = dict(seed=7)
    trials = [dict(period_d=3.0)]
    report = dict(seed=7, trials=trials)
    comparison.validate_masked(report, expected, trials)
    with pytest.raises(ValueError, match="seed"):
        comparison.validate_masked(report, dict(seed=6), trials)
    with pytest.raises(ValueError, match="injection"):
        comparison.validate_masked(report, expected, [dict(period_d=2.0)])
    path = comparison.save(report, tmp_path)
    with pytest.raises(FileExistsError):
        comparison.save(report, tmp_path)
    assert json.loads(path.read_text()) == report


def test_identical_models_on_shared_samples(monkeypatch):
    import os

    root = os.environ.get("EXOSEEKER_TEST_DATA")
    if not root:
        pytest.skip("requires two pinned WASP-18 files")
    monkeypatch.syspath_prepend(
        str(Path(__file__).resolve().parents[1] / "experiments")
    )
    import injection_recovery as ir

    from exoseeker import science

    paths = [
        Path(root) / "objects" / d for _, d in sorted(ir.CONTROL["products"].items())
    ]
    meta, masked = zip(
        *(ir.read_observation(path, s) for s, path in enumerate(paths, 2))
    )
    raw = [science.raw(p) for p in paths]
    rng = np.random.default_rng(ir.SEED)
    for k in ir.RATIOS:
        trial = ir.draw(rng, k, meta[0])
        for m, u in zip(masked, raw, strict=True):
            masked_model = ir.inject(m, trial)[1]
            full_model = ir.inject(u, trial)[1]
            shared = np.searchsorted(u[0], m[0])
            np.testing.assert_array_equal(m[0], u[0][shared])
            np.testing.assert_array_equal(masked_model, full_model[shared])
