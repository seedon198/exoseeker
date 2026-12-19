"""Offline fixtures in temporary stores. Never contact or modify a real archive."""

import csv
import io
import json

import pytest
import requests

from exoseeker import catalogs
from exoseeker.pipeline import schedule
from exoseeker.store import Store, encode

TIC = 100100827


def as_csv(source, *rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=catalogs.FIELDS[source].split(","))
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode()


def signal():
    return dict(
        period_d=1.0,
        duration_h=2.0,
        sampled_events=[{"btjd": float(day)} for day in range(10, 15)],
    )


def planet(**overrides):
    ps = dict(
        tic_id=f"TIC {TIC}",
        pl_name="fixture b",
        pl_tsystemref="BJD-TDB",
        pl_trandur=2,
        pl_orbper=1.0,
        pl_orbperlim=0,
        pl_tranmid=2457010,
        pl_tranmidlim=0,
        pl_tranmiderr1=0.001,
        pl_tranmiderr2=-0.002,
        pl_orbpererr1=0.0001,
        pl_orbpererr2=-0.0001,
    )
    items, _ = catalogs._parse("PS", [TIC], as_csv("PS", ps | overrides))
    return items[0]


def binary(period=1.0):
    row = dict(tess_id=TIC, signal_id=1, bjd0=10, period=period)
    return catalogs._parse("TESS-EBs", [TIC], as_csv("TESS-EBs", row))[0][0]


def test_observed_windows_and_period_aliases():
    result = catalogs._match(signal(), planet(), "PS")
    assert result["assessment"] == "ephemeris overlap"
    assert result["max_projected_error_min"] == pytest.approx(
        (0.002**2 + (0.0001 * 4) ** 2) ** 0.5 * 1440
    )
    assert result["overlap"] == 5
    for p, ratio in [(2, 0.5), (0.5, 2)]:
        alias = catalogs._match(signal(), binary(p), "TESS-EBs")
        assert alias["assessment"] == "harmonic overlap" and alias["ratio"] == ratio
    assert catalogs._match(signal(), planet(pl_tranmid=2457010.2), "PS")["overlap"] == 0
    assert (
        catalogs._match(signal(), planet(pl_orbper=4), "PS")["assessment"]
        == "different period"
    )
    few = signal()
    few["sampled_events"] = few["sampled_events"][:2]
    assert (
        catalogs._match(few, planet(), "PS")["assessment"]
        == "insufficient event agreement"
    )


def test_time_scale_and_large_uncertainty_are_not_secure_matches():
    for override in [
        {"pl_tsystemref": "HJD"},
        {"pl_tranmidlim": 1},
        {"pl_orbpererr1": 0.1},
    ]:
        assert (
            catalogs._match(signal(), planet(**override), "PS")["assessment"]
            == "timing uncertain"
        )
    assert (
        catalogs._match(signal(), planet(pl_orbperlim=1), "PS")["assessment"]
        == "missing period"
    )


def test_ctoi_with_missing_period_and_diamante_units():
    raw = as_csv(
        "CTOI", {"TIC ID": TIC, "CTOI": "100100827.01", "Transit Epoch (BJD)": 2457010}
    )
    row = catalogs._parse("CTOI", [TIC], raw)[0][0]
    assert row["period_d"] is None and row["name"].endswith(".01")
    raw = as_csv(
        "DIAmante",
        dict(ticID=TIC, t0Lin=10, t0Fit=11, periodLin=1, periodBLS=2, duration=0.1),
    )
    (linear, box), count = catalogs._parse("DIAmante", [TIC], raw)
    assert count == 1 and linear["epoch_bjd"] == 2457010
    assert box["period_d"] == 2 and box["duration_h"] == pytest.approx(2.4)


def test_schema_and_scope_errors():
    for raw in [
        b"unexpected,columns\n",
        as_csv("PS", dict(tic_id="TIC 9")),
        as_csv("PS", dict(tic_id=TIC, pl_orbper="nan", pl_orbperlim=0)),
        as_csv("PS", *([dict(tic_id=TIC, pl_name="fixture")] * 501)),
    ]:
        with pytest.raises(ValueError):
            catalogs._parse("PS", [TIC], raw)


def test_refresh_is_append_only_and_cannot_trigger_search(tmp_path, monkeypatch):
    store = Store(tmp_path)
    monkeypatch.setattr(catalogs.time, "sleep", lambda _: None)

    def collect(store, source, tics):
        assert tics == [TIC]
        records = {
            "PS": [planet(), planet(pl_tsystemref="HJD")],
            "TESS-EBs": [binary()],
        }.get(source, [])
        return dict(source=source, accessed=catalogs.time.time()), records

    monkeypatch.setattr(catalogs, "_collect", collect)
    assert catalogs.refresh(store)["runs"] == 0
    run = schedule(store, TIC, [2])
    with store.db(True) as db:
        comparison = db.execute(
            "SELECT parent FROM dependencies WHERE child=? AND position=0", (run,)
        ).fetchone()[0]
        db.execute(
            "INSERT INTO results VALUES (?,?,0)",
            (comparison, encode({"signal": signal()})),
        )
        db.execute(
            "UPDATE jobs SET state='completed',digest=? WHERE id=?", ("0" * 64, run)
        )
        before = db.execute("SELECT * FROM jobs ORDER BY id").fetchall()
    assert catalogs.refresh(store)["errors"] == {}

    def offline(store, source, tics):
        if source == "TOI":
            raise requests.Timeout("offline")
        return collect(store, source, tics)

    monkeypatch.setattr(catalogs, "_collect", offline)
    assert set(catalogs.refresh(store)["errors"]) == {"TOI"}
    with store.db() as db:
        assert db.execute("SELECT * FROM jobs ORDER BY id").fetchall() == before
        assert db.execute("SELECT count(*) FROM catalog_snapshots").fetchone()[0] == 10
        checks = [
            json.loads(r[0])
            for r in db.execute("SELECT summary FROM catalog_checks ORDER BY checked")
        ]
    assert [c["status"] for c in checks] == [
        "Conflicting catalog labels",
        "Incomplete verification",
    ]
    assert all(c["novelty"] == "not established" for c in checks)
    assert checks[0]["checks"][0]["matches"][0]["solutions"] == 2


def test_catalog_cache_validated_and_unexpected_response_rejected(
    tmp_path, monkeypatch
):
    store = Store(tmp_path)
    data = as_csv("CTOI", {"TIC ID": TIC, "CTOI": "100100827.01"})

    def request(self, url, **kwargs):
        assert url == catalogs.FILES["CTOI"]
        assert not self.trust_env and not kwargs["allow_redirects"]
        response = requests.Response()
        response._content_consumed = True
        response._content = data
        response.status_code = (
            304 if kwargs["headers"].get("If-None-Match") == "test-tag" else 200
        )
        response.headers["ETag"] = "test-tag"
        return response

    monkeypatch.setattr(requests.Session, "get", request)
    info, records = catalogs._collect(store, "CTOI", [TIC])
    assert info["http"] == 200
    info["module_sha256"] = catalogs.sha(catalogs.Path(catalogs.__file__))
    with store.db(True) as db:
        db.execute(
            "INSERT INTO catalog_snapshots VALUES('k','CTOI',0,?,?,NULL)",
            (encode(info), encode(records)),
        )
    cached, found = catalogs._collect(store, "CTOI", [TIC])
    assert cached["http"] == 304 and found == records
    with store.db(True) as db:
        db.execute("UPDATE catalog_snapshots SET records='[]'")
    with pytest.raises(ValueError, match="checksum mismatch"):
        catalogs._collect(store, "CTOI", [TIC])
    monkeypatch.setattr(catalogs, "LIMIT", 10)
    with pytest.raises(ValueError, match="response budget"):
        catalogs._collect(store, "CTOI", [TIC + 1])
