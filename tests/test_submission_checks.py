"""Synthetic in-memory report shapes, never written to a science store."""

import copy
import json
import socket

import pytest
from astropy.coordinates import EarthLocation, SkyCoord
from astropy.time import Time
from astropy.utils import iers

from exoseeker.submission_checks import _bjd, assess

AS_OF = 1797729000


@pytest.fixture
def report():
    parameters = dict(
        period_d=2, epoch_bjd_tdb=2461300.5, duration_h=3, depth_percent=0.5
    )
    sources = ("PS", "TOI", "CTOI", "TESS-EBs", "DIAmante")
    checks = [dict(source=s, snapshot="test", matches=[]) for s in sources]
    checks[0]["matches"] = [dict(assessment="ephemeris overlap", ratio=1)]
    return dict(
        tic=123,
        sample="development control",
        state="completed",
        outcome="known planet control recovered",
        nearest_period_ratio=1,
        host=dict(TICID=123, RA_OBJ=98.124, DEC_OBJ=-39.23),
        reference=dict(parameters, kind="planet"),
        signal=dict(
            parameters,
            baseline_d=8,
            formal_depth_error_percent=0.01,
            flags=[],
            sampled_events=[dict(btjd=d, points=12) for d in (4300.5, 4302.5, 4306.5)],
        ),
        diagnostics=dict(windows=3, supported=3),
        tls=dict(agreement="period and timing consistent"),
        catalog=dict(
            status="Known planet ephemeris", checked=AS_OF - 100, checks=checks
        ),
    )


def rows(assessment):
    return {c["key"]: c for c in assessment["checks"]}


def test_scope_units_privacy_and_offline_replay(report, monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail("network attempted")

    monkeypatch.setattr(socket.socket, "connect", offline)
    report.update(review="follow_up", history=[{"note": "private"}])
    source = copy.deepcopy(report)
    result = assess(report, AS_OF)
    assert source == report
    assert result == assess(report | dict(review="rejected", history=[]), AS_OF)
    assert "private" not in json.dumps(result, allow_nan=False)
    checks = rows(result)
    assert result["as_of"] == AS_OF
    for key in ("scope", "publication"):
        assert checks[key]["state"] == "blocked"
        assert checks[key]["detail"] in result["blockers"]
    assert "paper URL" in checks["publication"]["detail"]
    assert "5000.0 ppm" in checks["parameters"]["detail"]
    assert "2461300.5000000 BJD TDB" in checks["parameters"]["detail"]
    assert "100.00 ppm" in checks["uncertainties"]["detail"]
    assert "Missing BLS period" in checks["uncertainties"]["detail"]
    assert "Stale" in checks["timing"]["detail"]
    assert checks["follow_up"]["state"] == "missing"
    assert checks["blends"]["state"] == "missing"


def test_geocentre_boundary_and_future_complete_boxes(report):
    with iers.conf.set_temp("auto_download", False):
        t = Time(
            AS_OF,
            format="unix",
            scale="utc",
            location=EarthLocation.from_geocentric(0, 0, 0, unit="m"),
        )
        sky = SkyCoord(98.124, -39.23, unit="deg")
        bjd = (t.tdb + t.light_travel_time(sky)).jd
    assert abs(_bjd(AS_OF, 98.124, -39.23) - bjd) < 1e-8
    windows = assess(report, AS_OF)["windows"]
    assert [w["cycle"] for w in windows] == [48, 49, 50]
    for w in windows:
        mid = 2461300.5 + 2 * w["cycle"]
        assert w == dict(
            cycle=w["cycle"],
            epoch_bjd_tdb=mid,
            start_bjd_tdb=mid - 3 / 48,
            end_bjd_tdb=mid + 3 / 48,
        )
    assert windows[0]["start_bjd_tdb"] - 2 < bjd < windows[0]["start_bjd_tdb"]
    # Skip an event already under way even if its midpoint is still ahead.
    report["catalog"]["checked"] -= 86400
    assert assess(report, AS_OF - 5500)["windows"] == windows
    assert assess(report, AS_OF - 14000)["windows"][0]["cycle"] == 47


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("period_d", 0),
        ("epoch_bjd_tdb", 4300.5),
        ("depth_percent", 100.1),
        ("depth_percent", -1),
        ("duration_h", 48),
        ("duration_h", None),
        ("period_d", float("nan")),
        ("duration_h", float("inf")),
        ("period_d", True),
        ("sampled_events", None),
        ("baseline_d", 0),
        ("flags", ["odd/even mismatch"]),
        ("period_d", 1),
        ("sampled_events", [{"btjd": 4300.5, "points": 3}] * 3),
    ],
)
def test_no_projection_when_measurement_invalid_or_unresolved(report, key, value):
    report["signal"][key] = value
    result = assess(report, AS_OF)
    assert not result["windows"]
    assert rows(result)["timing"]["state"] == "blocked"
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize(
    "change",
    [
        {"sample": "injection"},
        {"state": "invalid"},
        {"outcome": "EB match unresolved"},
        {"outcome": "planet control missed"},
        {"nearest_period_ratio": 0.5},
        {"diagnostics": None},
        {"catalog": None},
        {"tls": None},
        {"host": None},
    ],
)
def test_no_projection_on_ambiguous_or_unverified_inputs(report, change):
    assert not assess(report | change, AS_OF)["windows"]


@pytest.mark.parametrize(
    "problem", ["conflict", "alias", "error", "missing", "future", "empty"]
)
def test_catalog_safeguards(report, problem):
    c = report["catalog"]
    if problem == "conflict":
        c["status"] = "Conflicting catalog labels"
    elif problem == "alias":
        c["checks"][1]["matches"] = [dict(assessment="harmonic overlap", ratio=2)]
    elif problem == "error":
        c["checks"][3]["error"] = "private diagnostic"
    elif problem == "missing":
        c["checks"].pop()
    elif problem == "future":
        c["checked"] = AS_OF + 1
    else:
        c["checks"][0]["matches"] = []
    result = assess(report, AS_OF)
    assert "private" not in json.dumps(result)
    assert not result["windows"]
    assert rows(result)["catalog"]["state"] == "blocked"


def test_fit_errors_are_separate_and_supplemental_evidence_is_limited(report):
    percentiles = {
        k: [v * 0.9999, v, v * 1.0001]
        for k, v in report["reference"].items()
        if k != "kind"
    }
    original = assess(report, AS_OF)
    report.update(
        fit=dict(bootstrap=dict(percentiles=percentiles, accepted=15)),
        sensitivity=dict(state="completed"),
        gaia=dict(center="test"),
        aperture=dict(events=[]),
    )
    result = assess(report, AS_OF)
    assert result["windows"] == original["windows"]
    checks = rows(result)
    assert (
        "15 separate physical-fit bootstrap draws" in checks["uncertainties"]["detail"]
    )
    assert "pixel analysis" in checks["blends"]["detail"]
    assert "same data" in checks["follow_up"]["detail"]
    assert checks["follow_up"]["state"] == "missing"


def test_empty_report_and_invalid_dates():
    assert not assess({}, AS_OF)["windows"]
    for t in (True, -1, float("nan"), float("inf"), 1e20):
        with pytest.raises(ValueError):
            assess({}, t)
