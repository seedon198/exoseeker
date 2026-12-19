import os
from pathlib import Path

import numpy as np
import pytest

from experiments.variable import run as variable


def test_frozen_identity_and_ratios():
    cfg = variable.design()
    assert (cfg["tic"], cfg["sector"], cfg["obsid"]) == (50745582, 6, 62247665)
    for ratio in cfg["period_ratios"]:
        result = variable.compare(cfg["rotation_d"] * ratio * 1.001, cfg)
        assert result["within_tolerance"] and result["nearest_ratio"] == ratio
    assert not variable.compare(cfg["rotation_d"] * 1.003, cfg)["within_tolerance"]


def test_fixed_frequency_amplitude_with_irregular_samples():
    t = np.array([0.0, 0.23, 0.71, 1.12, 2.2, 5.4])
    omega = 2 * np.pi / 2
    y = 10 + 0.3 * np.cos(omega * t) + 0.4 * np.sin(omega * t)
    assert variable.amplitude(t, y, 2) == pytest.approx(10)
    with pytest.raises(ValueError, match="Degenerate"):
        variable.amplitude(t * 0, y, 2)


def test_reject_wrong_bytes_before_detection(tmp_path):
    (tmp_path / variable.design()["product"]).write_bytes(b"fixture")
    with pytest.raises(ValueError, match="Changed pilot bytes"):
        variable.run(tmp_path)


@pytest.mark.skipif(
    not os.environ.get("EXOSEEKER_VARIABLE"), reason="Needs pinned variable FITS"
)
def test_offline_real_variable():
    result = variable.run(Path(os.environ["EXOSEEKER_VARIABLE"]))
    assert result["separation_arcsec"] == pytest.approx(0.553, abs=0.001)
    assert not result["comparison"]["within_tolerance"]
    peak = result["signal"]
    assert peak["period_d"] == pytest.approx(1.11846628)
    assert peak["duration_h"] == 5.0 and len(peak["sampled_events"]) == 19
    assert not peak["flags"]
    assert result["rotation_peak_to_peak_percent"] == pytest.approx(
        {"pdcsap": 3.56824, "detrended": 0.07852}, abs=0.00001
    )
