"""No archive access. Verify arithmetic on isolated arrays."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location(
    "pixel_check", Path(__file__).resolve().parents[1] / "experiments/pixel_check.py"
)
pixels = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pixels)


def test_eclipsed_light_moment():
    # Constant source 9 at (0,0), eclipse source 1 at (2,3).
    outside = np.array([10.0, 2.0, 3.0])
    deficit = np.array([0.5, 1.0, 1.5])
    assert np.allclose(pixels.offset(outside, deficit), [1.8, 2.7])
    with pytest.raises(ValueError):
        pixels.offset(outside, np.zeros(3))


def test_linear_drift_and_window_coverage():
    t = pixels.T0 + np.arange(-120, 120) / 720
    good = np.ones(len(t), bool)
    [(cycle, groups)] = list(pixels.epochs(t, good))
    assert cycle == 0
    z = 1 + 0.1 * (t - pixels.T0)
    z[groups[0]] -= 0.04
    assert pixels.difference(t, z, groups)[1] == pytest.approx(0.04)
    good[groups[-1]] = False
    assert not list(pixels.epochs(t, good))


def test_reject_bad_range(tmp_path, monkeypatch):
    import requests

    dest = tmp_path / pixels.NAME
    partial = dest.with_suffix(".fits.part")
    partial.write_bytes(b"1234")
    monkeypatch.setattr(pixels, "TPF", dest)

    def wrong_range(self, url, **kwargs):
        r = requests.Response()
        assert kwargs["headers"]["Range"] == "bytes=4-"
        r.status_code = 206
        r.headers["Content-Range"] = f"bytes 0-{pixels.SIZE - 1}/{pixels.SIZE}"
        r._content_consumed = True
        return r

    monkeypatch.setattr(requests.Session, "get", wrong_range)
    with pytest.raises(ValueError, match="range"):
        pixels.acquire()
    assert partial.read_bytes() == b"1234" and not dest.exists()


def test_registered_pixel_geometry():
    from astropy.wcs import WCS

    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crpix = [2.0, 2.0]
    w.wcs.crval = [0.0, 0.0]
    w.wcs.cdelt = [-0.01, 0.01]
    mask = np.zeros((3, 3), bool)
    mask[1, 1] = True
    ref = dict(source_id="1", ra_at_epoch_deg=0, dec_at_epoch_deg=0)
    secondary = dict(ref, source_id="2", ra_at_epoch_deg=0.01)
    points = pixels.gaia_geometry(
        w.to_header(), mask, dict(target=ref, neighbors=[secondary])
    )
    assert points[0]["inside"] and not points[1]["inside"]


def test_optional_control_difference_images():
    """Only when both the private cache and matching Gaia extract exist."""
    gaia = pixels.ROOT / "results" / "gaia" / "9054370.json"
    if not pixels.TPF.exists() or not gaia.is_file():
        pytest.skip("No complete optional TIC 9054370 TPF and Gaia diagnostic")
    result = pixels.run(pixels.ROOT / "data" / "objects", gaia)
    assert result["tpf_sha256"] == pixels.sha(pixels.TPF)
    assert np.count_nonzero(result["aperture"]) == 22
    assert len(result["events"]) >= 3
    for event in result["events"]:
        stamp = np.asarray(event["image_e_per_s"])
        assert stamp.shape == (13, 11)
        assert np.isfinite(stamp).all()
        assert not stamp[~np.asarray(result["aperture"], bool)].any()
        assert np.isfinite(event["pixel_offset"]).all()
