import math
import os

import pytest

from experiments.blind.photometry import audit, diagnose


@pytest.fixture
def event():
    return dict(
        depth_percent=100.0,
        period_d=2.0,
        duration_h=4.0,
        sampled_events=[dict(btjd=1.0, points=3)],
        points=5,
    )


def test_depth_and_flux_are_independent_diagnostics(event):
    times = [0, 0.99, 1, 1.01, 2]
    case = diagnose(times, [5, 0, -2, 4, 3], event, 0.5)
    assert case["nonpositive"] == case["windows"][0]["nonpositive"] == 2
    assert case["nonpositive_window_medians"] == 1
    assert len(case["warnings"]) == 1 and not case["unit_baseline_depth_invalid"]
    case = diagnose(times, [1] * 5, event | dict(depth_percent=101), 0.28)
    assert case["unit_baseline_depth_invalid"] and len(case["warnings"]) == 2
    assert not event.get("warnings")


def test_unknown_crowding_and_empty_windows_are_inconclusive(event):
    row = diagnose([2, 3, 4, 5, 6], [1] * 5, event, math.nan)
    assert row["crowdsap"] is None and len(row["warnings"]) == 2
    assert row["windows"][0]["median_e_per_s"] is None
    assert not row["nonpositive_window_medians"]
    row = diagnose([2, 3, 4, 5, 6], [1] * 5, event | dict(sampled_events=[]), 1)
    assert row["warnings"] == ["No sampled windows"]


@pytest.mark.parametrize(
    "change",
    [
        dict(points=6),
        dict(depth_percent=math.inf),
        dict(duration_h=0),
        dict(sampled_events=[dict(btjd=1.0, points=3)] * 2),
    ],
)
def test_bad_signal_cannot_be_scored(event, change):
    with pytest.raises(ValueError):
        diagnose([0, 0.99, 1, 1.01, 2], [10] * 5, event | change, 0.9)


def test_original_shape_controls():
    directory = os.getenv("EXOSEEKER_BLIND")
    if not directory:
        pytest.skip("Requires the frozen original shape study")
    result = audit(directory)
    assert (result["controls"], result["flagged"], result["invalid_depths"]) == (
        24,
        3,
        1,
    )
    (bad,) = [row for row in result["targets"] if row["unit_baseline_depth_invalid"]]
    assert bad["name"] == "OGLE-TR-56 b"
    assert (bad["selected"], bad["nonpositive"]) == (18412, 1002)
    assert [e["nonpositive"] for e in bad["windows"]] == [6, 4, 46]
    assert bad["windows"][-1]["median_e_per_s"] == pytest.approx(-41.19, abs=0.005)
