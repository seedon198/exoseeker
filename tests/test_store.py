import json
from threading import Event

import pytest
from fastapi.testclient import TestClient

from exoseeker import archive, science, worker
from exoseeker.api import create_app
from exoseeker.backup import backup, restore
from exoseeker.pipeline import CONTROLS, schedule
from exoseeker.store import Store

TIC = 100100827


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "state")


def counts(store):
    with store.db() as db:
        return dict(db.execute("SELECT stage,count(*) FROM jobs GROUP BY stage"))


def test_incremental_graph(store):
    first = schedule(store, TIC, [2])
    assert first == schedule(store, TIC, [2])
    assert sum(counts(store).values()) == 8
    schedule(store, TIC, [2, 3])
    assert counts(store) == dict.fromkeys(counts(store), 2)
    ref = CONTROLS[str(TIC)]["reference"] | {"snapshot": "test-only"}
    schedule(store, TIC, [2], reference=ref)
    assert counts(store)["report"] == counts(store)["compare"] == 3
    assert counts(store)["search"] == 2
    schedule(store, TIC, [2], grid=science.GRID | {"high_d": 6})
    assert counts(store)["search"] == 3
    assert counts(store)["preprocess"] == 2
    with pytest.raises(ValueError):
        schedule(store, TIC, [999])


def test_revision(store):
    with store.db(True) as db:
        p = store.enqueue(db, TIC, "preprocess", {})
        first = store.enqueue(db, TIC, "search", {}, [p])
        second = store.enqueue(db, TIC, "search", {}, [p], revision=2)
        assert first != second
    assert counts(store) == {"preprocess": 1, "search": 2}


def test_lease_and_corruption(store, tmp_path):
    schedule(store, TIC, [2])
    old = store.claim()
    assert store.renew(old["owner"]) == 1
    assert store.claim() is None
    with store.db(True) as db:
        db.execute("UPDATE jobs SET expires=0")
    new = store.claim()
    assert old["id"] == new["id"] and old["owner"] != new["owner"]
    assert not store.renew(old["owner"])
    temp = tmp_path / "stage"
    temp.write_bytes(b"fixture")
    with pytest.raises(RuntimeError, match="Lost lease"):
        store.publish(old, temp)
    temp.write_bytes(b"fixture")
    store.publish(new, temp)
    assert store.verify() == []
    next(store.objects.iterdir()).write_bytes(b"corrupt")
    assert store.verify(repair=True) == [new["id"]]
    assert store.claim()["id"] == new["id"]


def test_retry_and_quarantine(store):
    schedule(store, TIC, [2])
    job = store.claim()
    store.fail(job, ConnectionError())
    assert store.claim() is None
    store.retry(job["id"])
    store.fail(store.claim(), ValueError(), True)
    assert store.claim() is None
    with store.db() as db:
        assert [
            x[0] for x in db.execute("SELECT outcome FROM attempts ORDER BY started")
        ] == ["retry_pending", "quarantined"]


def test_snapshot(store, tmp_path):
    schedule(store, TIC, [2])
    store.claim()
    snap = backup(store, tmp_path / "copies")
    restored = Store(restore(snap, tmp_path / "restored"))
    assert restored.claim()["stage"] == "download"
    assert counts(store) == counts(restored)
    with pytest.raises(FileExistsError):
        restore(snap, store.root)
    (snap / "state.sqlite").write_bytes(b"corrupt")
    with pytest.raises(ValueError):
        restore(snap, tmp_path / "corrupt")


def test_dashboard(store):
    with TestClient(create_app(store), base_url="http://127.0.0.1") as api:
        assert "ExoSeeker" in api.get("/").text
        assert api.get("/api/status").json()["stars"] == 0
        assert api.post("/api/status").status_code == 405
        assert (
            api.get("/api/status", headers={"host": "attacker.example"}).status_code
            == 400
        )
        assert api.get("/reports/state.sqlite").status_code == 404


def test_backpressure(store):
    schedule(store, TIC, [2])
    assert worker.run(store, Event(), reserve_mb=10**12) == 1
    store.set("pause", "1")
    assert worker.run(store, Event()) == 1
    with store.db() as db:
        assert db.execute("select count(*) from attempts").fetchone()[0] == 0


def test_inventory_cursor_and_outage(store, monkeypatch):
    def disconnected(tic):
        raise ConnectionError("offline")

    monkeypatch.setattr(archive, "inventory", disconnected)
    for _ in CONTROLS:
        assert archive.sync_one(store, 3600)
    assert not archive.sync_one(store, 3600)
    assert counts(store) == {}
    with store.db(True) as db:
        assert db.execute("SELECT min(failures) FROM cursors").fetchone()[0] == 1
        db.execute("UPDATE cursors SET due=0 WHERE tic=?", (TIC,))

    def inventory(tic):
        return [
            dict(dataRights="PUBLIC", dataURL="mast:TESS/product/" + name)
            for name in [*CONTROLS[str(tic)]["products"], "unknown.fits"]
        ]

    monkeypatch.setattr(archive, "inventory", inventory)
    assert archive.sync_one(store, 3600)
    assert counts(store)["download"] == 2
    assert not archive.sync_one(store, 3600)
    with store.db() as db:
        assert (
            len(json.loads(db.execute("SELECT records FROM inventory").fetchone()[0]))
            == 3
        )
