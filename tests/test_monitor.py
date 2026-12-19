import time
from threading import Event, Thread

from exoseeker import monitor
from exoseeker.store import Store
from exoseeker.worker import run


def test_health_gaps_are_not_interpolated(tmp_path):
    store = Store(tmp_path)
    t0 = 1_800_000_000
    for offset, worker, state in [
        (0, "A", "available"),
        (1, "A", "available"),
        (1, "A", "available"),
        (3, "B", "paused"),
    ]:
        monitor.sample(store, worker, state, t0 + offset * monitor.INTERVAL)
    with store.db() as db:
        out = monitor.summary(db, t0 + monitor.INTERVAL * 4)
        assert out["samples"] == 3 and out["missing_since_first"] == 1
        assert out["instances"] == 2 and out["limited"] == 1
        assert out["network"] is None
        assert out["rss_peak"] > 0
        assert monitor.summary(db, t0 + monitor.SPAN + 86400)["samples"] == 0


def test_audit_interval_and_quarantine_report(tmp_path):
    store = Store(tmp_path)
    now = time.time()
    assert monitor.audit(store, now) == []
    assert monitor.audit(store, now + 1) is None
    with store.db(True) as db:
        record = store.enqueue(db, 888, "search", {})
        db.execute("UPDATE jobs SET digest=?,state='completed'", ("0" * 64,))
    assert monitor.audit(store, now + monitor.AUDIT_PERIOD) == [record]
    with store.db() as db:
        s = monitor.summary(db, now + monitor.AUDIT_PERIOD)
        assert s["integrity"]["bad"] == s["audit_alerts"] == 1
        assert db.execute("SELECT state FROM jobs").fetchone()[0] == "queued"


def test_worker_records_without_dashboard(tmp_path):
    store = Store(tmp_path)
    done = Event()
    thread = Thread(
        target=run,
        args=(store, done),
        kwargs=dict(continuous=True, sync_hours=0, poll=1),
    )
    thread.start()
    try:
        end = time.time() + 5
        while time.time() < end:
            with store.db() as db:
                if monitor.summary(db)["samples"]:
                    break
            time.sleep(0.1)
        else:
            raise AssertionError("Worker did not report")
    finally:
        done.set()
        thread.join(4)
    assert not thread.is_alive()
    with store.db() as db:
        assert monitor.summary(db)["integrity"]["bad"] == 0


def test_closed_windows_are_retained_including_an_outage(tmp_path):
    import json

    s = Store(tmp_path)
    start = 1_800_000_000
    monitor.sample(s, "first", "paused", start)
    monitor.audit(s, start)
    monitor.sample(s, "first", "available", start + monitor.INTERVAL)
    monitor.sample(s, "second", "available", start + monitor.SPAN)
    with s.db() as db:
        archived = monitor.summary(db, start + monitor.SPAN)["previous"]
    assert archived["start"] == start and archived["end"] == start + monitor.SPAN
    assert archived["samples"] == 2 and archived["missing"] == 1438
    assert archived["audits"] == 1 and archived["limited"] == 1
    assert archived["instances"] == 1
    monitor.sample(s, "third", "available", start + monitor.SPAN * 10)
    with s.db() as db:
        logs = [
            json.loads(r[0])
            for r in db.execute(
                "SELECT detail FROM events WHERE action='monitoring window' ORDER BY id"
            )
        ]
        assert [r["samples"] for r in logs] == [2, 1, 0]
        assert logs[0] == archived
        assert logs[2]["missing"] == 8 * 1440
        assert db.execute("SELECT count(*) FROM observations_health").fetchone()[0] == 1
