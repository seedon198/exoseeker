import numpy as np
import pytest

from exoseeker import science


def test_artificial_clean_box():
    # Purely in-memory unit fixture. No worker, reports or archive identifiers.
    t = np.arange(0, 15, 0.005)
    y = np.ones_like(t)
    y[abs((t - 0.3 + 1) % 2 - 1) < 0.05] -= 0.01
    e = np.full_like(t, 0.001)
    c = science.detrend(t, y, e, 0.005)
    peak = science.search(c["t"], c["y"], c["e"])
    signal = science.vet(c, peak)
    assert abs(signal["period_d"] - 2) < 0.001
    assert abs(signal["depth_percent"] - 1) < 0.1
    assert signal["flags"] == []
    assert abs(signal["odd_even_secondary_percent"][2]) < 0.01
    with pytest.raises(ValueError):
        science.combine([c, c])


def test_no_false_zero_period():
    signal = dict(
        period_d=1,
        epoch_bjd_tdb=2457000,
        depth_percent=1,
        duration_h=2,
        sampled_events=[1, 2, 3],
    )
    ref = signal | {"period_d": 2, "kind": "planet"}
    assert science.compare(signal, ref)["outcome"] == "planet control missed"
    assert science.compare(signal, ref | {"kind": "EB"})["nearest_period_ratio"] == 0.5
