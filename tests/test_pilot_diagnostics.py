import os
from pathlib import Path

import numpy as np
import pytest

from experiments.pilot_diagnostics import run as diagnostic


def test_reference_phase_wrap_and_missing_bins():
    times = np.arange(-100, 100) / 100
    flux = np.ones_like(times)
    flux[np.abs(times - np.round(times)) < 0.02] = 0.98
    flux[np.abs(times - 0.5 - np.round(times - 0.5)) < 0.02] = 0.999
    fold = diagnostic.profile(times, flux, 1, 0)
    assert fold["primary_secondary_deficit_percent"] == pytest.approx([2, 0.1])
    with pytest.raises(ValueError, match="Incomplete"):
        diagnostic.profile(times[:10], flux[:10], 1, 0)


def test_diagnostic_refuses_unpinned_original(tmp_path):
    (tmp_path / "report.json").write_text("{}")
    with pytest.raises(ValueError, match="Original report"):
        diagnostic.run(tmp_path)


@pytest.mark.skipif(
    not os.environ.get("EXOSEEKER_PILOT"), reason="Needs original frozen pilot"
)
def test_real_diagnostics():
    data = diagnostic.run(Path(os.environ["EXOSEEKER_PILOT"]))
    first, second = data["cases"]
    a, b = first["diagnostics"]
    assert a["comparison"]["outcome"] == "EB unflagged"
    assert a["comparison"] == b["comparison"]
    assert a["odd_even_secondary_percent"][2] == pytest.approx(0.10927, abs=0.00001)
    c, d = second["diagnostics"]
    assert c["comparison"]["outcome"] == "EB unresolved"
    assert c["comparison"]["period_d"] == pytest.approx(0.90000207)
    assert d["comparison"]["period_d"] == pytest.approx(0.90594568)
    for g in (c, d):
        assert g["comparison"]["duration_h"] == g["max_hours"]
        assert not g["probes"][0]["in_band"]
        assert all(p["duration"] < p["period_d"] / 2 for p in g["probes"])
    assert second["filtered_profile"]["phase_range_95_minus_5_percent"] > 8
