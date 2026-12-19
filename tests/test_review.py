import io
import os
import sqlite3
import zipfile
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from exoseeker.api import create_app
from exoseeker.backup import backup, restore
from exoseeker.diagnostics import CONFIG, event_offsets
from exoseeker.evidence import agreement
from exoseeker.pipeline import schedule
from exoseeker.store import Store
from exoseeker.worker import catalog_due, worker_lock

headers = {"X-ExoSeeker": "review", "Origin": "http://127.0.0.1"}


def test_pause_origin_and_exclusive_worker(tmp_path):
    store = Store(tmp_path)
    with TestClient(create_app(store), base_url=headers["Origin"]) as client:
        for wrong in [
            {},
            headers | {"Origin": "http://evil.invalid"},
            headers | {"Sec-Fetch-Site": "cross-site"},
        ]:
            assert client.post("/api/worker/pause", headers=wrong).status_code == 403
        assert not store.setting("pause")
        for action, value in [("pause", "1"), ("resume", "0")]:
            assert (
                client.post("/api/worker/" + action, headers=headers).status_code == 200
            )
            assert store.setting("pause") == value
        assert client.post("/api/worker/erase", headers=headers).status_code == 422
        assert client.get("/api/runs/fake/plot").status_code == 404
    with worker_lock(store):
        with pytest.raises(RuntimeError, match="already active"), worker_lock(store):
            pytest.fail("lock should be exclusive")
    assert not catalog_due(store, 1e9, 7)


def test_append_only_review(tmp_path):
    store = Store(tmp_path / "dev")
    run = schedule(store, 100100827, [2])
    url = f"/api/runs/{run}/review"
    with TestClient(
        create_app(store), base_url=headers["Origin"], headers=headers
    ) as client:
        assert client.post(url, json={"action": "follow_up"}).status_code == 404
        fixture = tmp_path / "fake"
        fixture.write_bytes(b"unit fixture")
        import hashlib

        digest = hashlib.sha256(fixture.read_bytes()).hexdigest()
        fixture.rename(store.artifact(digest))
        with store.db(True) as db:
            db.execute(
                "UPDATE jobs SET state='completed',digest=? WHERE id=?", (digest, run)
            )
        assert catalog_due(store, 1e9, 7)
        assert not catalog_due(store, 1e9, 0)
        store.set("catalog_attempt", str(1e9))
        assert not catalog_due(store, 1e9 + 100, 7)
        for body in [
            {"action": "confirmed"},
            {"action": "rejected", "note": "   "},
            {"action": "note", "note": "x" * 4001},
        ]:
            assert client.post(url, json=body).status_code == 422
        for a in ("shortlisted", "rejected", "note", "unreviewed", "follow_up"):
            r = client.post(
                url, json={"action": a, "note": "inspect <examples> & flags"}
            )
            assert r.status_code == 200
            assert r.json()["review"] == ("rejected" if a == "note" else a)
        assert len(r.json()["history"]) == 5
    restored = Store(restore(backup(store, tmp_path / "snapshots"), tmp_path / "new"))
    with restored.db() as db:
        assert db.execute("SELECT count(*) FROM reviews").fetchone()[0] == 5
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM reviews")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE reviews SET note='oops'")


def test_centroids():
    t = np.linspace(-1.25, 1.25, 101)
    xy = np.column_stack([10 + t, 1 - 2 * t])
    xy[abs(t) < 0.5, 0] += 0.002
    event = event_offsets(t, xy, 0, 1, CONFIG)
    assert event["supported"]
    assert np.allclose(event["offset"], [2, 0], atol=1e-7)
    poor = event_offsets(t[t > 0], None, 0, 1, CONFIG)
    assert poor["offset"] is None and not poor["supported"]
    assert event_offsets(t, None, 0, 1, CONFIG)["offset"] is None


def test_consistency_has_phase_and_alias_guards():
    base = dict(
        period_d=2,
        duration_h=2,
        sampled_events=[{"btjd": 10.0 + i * 2} for i in range(10)],
    )
    tls = dict(period_d=2, duration_h=2, sampled_events=10, epoch_bjd_tdb=2457010)
    assert agreement(base, tls) == "period and timing consistent"
    assert agreement(base, tls | {"period_d": 1}) == "possible period alias"
    assert agreement(base, tls | {"epoch_bjd_tdb": 2457010.2}) == "timing disagreement"


@pytest.mark.skipif(
    not os.getenv("EXOSEEKER_TEST_DATA"), reason="real control store required"
)
def test_interactive_data_and_private_notes(tmp_path):
    original = Store(Path(os.environ["EXOSEEKER_TEST_DATA"]))
    store = Store(
        restore(backup(original, tmp_path / "copy", record=False), tmp_path / "dev")
    )
    with TestClient(
        create_app(store), base_url=headers["Origin"], headers=headers
    ) as client:
        status = client.get("/api/status").json()
        (r,) = [
            r
            for r in status["reports"]
            if r["tic"] == 100100827 and r["sectors"] == [2, 3]
        ]
        key = r["id"]
        data = client.get(f"/api/runs/{key}/plot").json()
        assert len(data["t"]) == len(data["y"]) == len(data["flux"]) == 31154
        assert len(data["power"]) == len(data["period"]) <= 4000
        assert set(data["sector"]) == {2, 3}
        assert r["diagnostics"]["supported"] == 46
        assert client.post(
            f"/api/runs/{key}/review",
            json=dict(action="note", note="private review sentinel"),
        ).is_success
        with zipfile.ZipFile(io.BytesIO(client.get("/reports/" + key).content)) as z:
            assert z.testzip() is None
            assert "supplement/diagnostics.json" in z.namelist()
            if r["fit"]:
                assert any(f.startswith("supplement/fits/") for f in z.namelist())
            if r["gaia"]:
                assert any(f.startswith("supplement/gaia/") for f in z.namelist())
            if r["tls"]:
                assert "supplement/agreement.json" in z.namelist()
            if r["catalog"]:
                assert "supplement/catalogs/check.json" in z.namelist()
            assert all(
                b"private review sentinel" not in z.read(name) for name in z.namelist()
            )

        if r["catalog"]:
            with store.db(True) as db:
                db.execute("UPDATE catalog_checks SET summary='{}' WHERE run=?", (key,))
            assert client.get("/reports/" + key).status_code == 503
            reports = client.get("/api/status").json()["reports"]
            item = next(x for x in reports if x["id"] == key)
            assert item["catalog"]["status"] == "Catalog integrity failure"
            assert store.verify()


@pytest.mark.skipif(
    not os.getenv("EXOSEEKER_TEST_DATA"), reason="real control store required"
)
def test_evidence_reuse_and_tampering(tmp_path):
    import hashlib
    import json

    from exoseeker.evidence import ingest_fit, ingest_gaia, ingest_tls

    source = Store(os.environ["EXOSEEKER_TEST_DATA"])
    store = Store(
        restore(backup(source, tmp_path / "backup", record=False), tmp_path / "copy")
    )
    with store.db() as db:
        rows = db.execute(
            "SELECT * FROM analysis_evidence WHERE algorithm IN ('TLS','Gaia DR3','BATMAN')"
        ).fetchall()
        if not rows:
            pytest.skip("no external evidence in this control store")
        attempts = db.execute("SELECT count(*) FROM attempts").fetchone()[0]
        count = db.execute("SELECT count(*) FROM evidence_links").fetchone()[0]
    for row in rows:
        path = tmp_path / (row["digest"] + ".json")
        path.write_bytes(row["payload"])
        fn = {"TLS": ingest_tls, "Gaia DR3": ingest_gaia, "BATMAN": ingest_fit}[
            row["algorithm"]
        ]
        assert fn(store, path)["digest"] == row["digest"]
        contents = json.loads(path.read_bytes())
        contents["inputs"][0]["sha256"] = "0" * 64
        altered = json.dumps(contents).encode()
        altered_path = tmp_path / (hashlib.sha256(altered).hexdigest() + ".json")
        altered_path.write_bytes(altered)
        with pytest.raises(ValueError):
            fn(store, altered_path)
    with store.db() as db:
        assert db.execute("SELECT count(*) FROM attempts").fetchone()[0] == attempts
        assert db.execute("SELECT count(*) FROM evidence_links").fetchone()[0] == count
