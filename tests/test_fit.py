"""Numerical checks of the isolated control fitter. No worker submissions."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location(
    "physical_fit", Path(__file__).resolve().parents[1] / "experiments/physical_fit.py"
)
physical = importlib.util.module_from_spec(spec)
spec.loader.exec_module(physical)


def test_duration_and_midpoint_integration():
    x = np.array([0.0, 2.0, 0.1, 5.0, 0.0])
    cadence = 120 / 86400
    description = physical.describe(x, 1400.0, cadence)
    duration = 2 / np.pi * np.arcsin(1.1 / 5)
    assert description["duration_h"] == pytest.approx(24 * duration)
    assert description["epoch_bjd_tdb"] == 2458400.0
    t = np.array([0.0, duration / 2, 0.25])
    m = physical.model(x, t, cadence)
    assert m[0] < m[1] < 1 and m[2] == pytest.approx(1)
    n = physical.CONFIG["subsamples"]
    offsets = ((np.arange(n) + 0.5) / n - 0.5) * cadence
    params = physical.parameters(x)
    sub = physical.batman.TransitModel(
        params, (t[:, None] + offsets).ravel()
    ).light_curve(params)
    np.testing.assert_allclose(m, sub.reshape(-1, n).mean(axis=1), rtol=0, atol=1e-12)


def test_shoulder_normalization_and_block_identity():
    # Linear continuum with a purely artificial box for a normalization check.
    hours = np.arange(-5.0, 5.0, 1 / 30)
    t = np.concatenate([1400 + 2 * i + hours / 24 for i in range(8)])
    offset = ((t - 1400 + 1) % 2 - 1) * 24
    baseline = 100 + offset
    y = baseline * np.where(np.abs(offset) < 1, 0.99, 1.0)
    keep = (t < 1414) | (offset < 0)
    # Remove all right-hand shoulder samples for the last event.
    t, y = t[keep], y[keep]
    curve = dict(t=t, flux=y, e=np.full_like(y, 0.1), trend=np.ones_like(y))
    bls = dict(epoch_bjd_tdb=2458400.0, period_d=2.0, duration_h=2.0)
    _, (dt, normalized, _, event) = physical.events(curve, bls)
    assert np.unique(event).tolist() == list(range(7))
    expected = np.where(np.abs(((dt + 1) % 2 - 1) * 24) < 1, 0.99, 1.0)
    np.testing.assert_allclose(normalized, expected, rtol=0, atol=1e-11)


def test_plot_alignment():
    data = physical.binned(
        np.array([0.0, 0.01, 0.1]),
        np.array([1.0, 0.99, 1.0]),
        np.array([1.0, 0.98, 1.0]),
        np.array([1.0, 0.5, 1.0]),
    )
    assert data["hours"] == pytest.approx([0.008, 0.1])
    assert data["flux"] == pytest.approx([0.992, 1.0])
    assert data["residual_ppm"] == pytest.approx([8000.0, 0.0])


def test_fit_report_integrity(tmp_path, monkeypatch):
    monkeypatch.setattr(physical, "CASES", {0: []})
    monkeypatch.setattr(physical, "load", lambda *_: (dict(sample="test"), {}, {}))
    monkeypatch.setattr(
        physical,
        "fit",
        lambda *_: dict(
            sample="test", signal={"test": 1}, elapsed_s=1, bootstrap={"ok": True}
        ),
    )
    physical.run(tmp_path, tmp_path)
    path = tmp_path / "0.json"
    path.write_bytes(path.read_bytes().replace(b'"test": 1', b'"test": 2'))
    with pytest.raises(ValueError, match="Damaged"):
        physical.run(tmp_path, tmp_path)
