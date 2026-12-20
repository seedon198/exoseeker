"""Local fixtures for the offline telemetry verifier. No live worker, writes or queries."""

import json
import time
from pathlib import Path

import pytest

from exoseeker import backup, campaigns, monitor
from exoseeker.store import Store, encode, identity, sha

ROOT = Path(__file__).resolve().parents[1]
with pytest.MonkeyPatch.context() as imports:
    imports.syspath_prepend(str(ROOT))
    from scripts import stability as s

START = 1_800_000_000
SLOT = START // s.STEP
END = START + monitor.SPAN


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "isolated")


def samples(store, offsets):
    with store.db(True) as db:
        db.executemany(
            """INSERT INTO observations_health VALUES(?,?,'a','available',0,0,0,
                   1000,2147483648,42,51,NULL,NULL)""",
            [(SLOT + i, START + i * s.STEP + 10) for i in offsets],
        )
        last = max(offsets)
        monitor.archive_windows(db, SLOT + last, START + last * s.STEP + 10)


def test_empty_store_and_private_wal_capture(store, capsys):
    before = s.report(store.root)
    assert not before["recent_heartbeat"]
    assert before["first_fixed_start_utc"] is None
    assert before["trailing"]["earliest_full_streak_end_utc"] is None
    assert all(not r["snapshot_verified"] for r in before["archive_cursors"])
    assert before["backup"]["latest_check"] == "not requested"
    with store.db() as db:
        db.execute("PRAGMA wal_autocheckpoint=0")
        db.execute("INSERT INTO settings VALUES('heartbeat',?)", (str(time.time()),))
        db.execute("INSERT INTO events VALUES(1,?, 'backup','private')", (time.time(),))

        def state():
            return {
                p.name: (p.stat().st_mtime_ns, sha(p))
                for p in store.root.glob("state.sqlite*")
            }

        generation = state()
        assert s.main(["--root", str(store.root)]) == 0
        out = capsys.readouterr().out
        assert "private" not in out and "approved" not in out
        assert json.loads(out)["recent_heartbeat"] and state() == generation


def test_open_slot_never_completes_full_interval(store):
    samples(store, range(s.WIDTH))
    with store.db() as db:
        window, _ = s.trailing(db, SLOT, END - 1)
        assert window["current_slot_observed"]
        assert window["samples"] == s.WIDTH - 1 and window["missing"] == 0
        assert window["remaining_slots"] == 1
        assert window["earliest_full_streak_end_utc"] == s.utc(END)
        window, _ = s.trailing(db, SLOT, END)
        assert window["clean_sample_streak"] == s.WIDTH
        assert not window["current_slot_observed"]
        window, _ = s.trailing(db, SLOT, END + 2 * s.STEP)
        assert window["clean_sample_streak"] == 0
        assert window["missing"] == 2 and window["gaps"][0]["slots"] == 2


def test_internal_gaps_and_limited_samples_reset_streak(store):
    samples(store, [0, 1, 4, 5, 6, 7, 8])
    with store.db(True) as db:
        db.execute(
            "UPDATE observations_health SET state='paused' WHERE slot=?", (SLOT + 4,)
        )
        db.execute("UPDATE observations_health SET failed=1 WHERE slot=?", (SLOT + 5,))
        db.execute(
            "UPDATE observations_health SET instance='b' WHERE slot>=?", (SLOT + 7,)
        )
        r, _ = s.trailing(db, SLOT, START + 8 * s.STEP + 11)
        assert (r["samples"], r["missing"], r["limited"], r["issues"]) == (6, 2, 1, 1)
        assert r["gaps"] == [
            dict(
                start_utc=s.utc(START + 2 * s.STEP),
                end_utc=s.utc(START + 4 * s.STEP),
                slots=2,
            )
        ]
        assert r["instance_changes"] == 1 and r["clean_sample_streak"] == 1
        db.execute("UPDATE observations_health SET expired=1 WHERE slot=?", (SLOT + 8,))
        r, _ = s.trailing(db, SLOT, START + 8 * s.STEP + 11)
        assert r["clean_sample_streak"] == 0


@pytest.mark.parametrize(
    "action", ["worker started", "worker stopped", "pause", "resume", "restored"]
)
def test_unobserved_restart_or_pause_inside_sampled_slot(store, action):
    samples(store, range(s.WIDTH))
    with store.db(True) as db:
        db.execute(
            "INSERT INTO events(time,action,detail) VALUES(?,?,?)",
            (END - 10, action, "hidden"),
        )
        r, _ = s.trailing(db, SLOT, END)
        assert r["missing"] == 0 and r["samples"] == s.WIDTH
        assert r["clean_sample_streak"] == 0
        assert r["events_through_capture"] == {action: 1}
        assert r["earliest_full_streak_end_utc"] == s.utc(END + monitor.SPAN)


def test_integrity_alert_and_abandoned_attempt_between_samples(store):
    samples(store, range(s.WIDTH))
    with store.db(True) as db:
        db.execute(
            "INSERT INTO integrity_runs(checked,bad,detail) VALUES(?,1,'[]')",
            (START + 40,),
        )
        r, _ = s.trailing(db, SLOT, END)
        assert r["issues"] == 0 and r["audit_alerts"] == 1
        assert r["remaining_slots"] == 1
        key = store.enqueue(db, 1, "test", {})
        db.execute(
            "INSERT INTO attempts(owner,job,started,finished,outcome,environment) VALUES('a',?,?,?,'abandoned','{}')",
            (key, START, END - 1),
        )
        r, _ = s.trailing(db, SLOT, END)
        assert r["finished_attempts"] == {"abandoned": 1}
        assert r["remaining_slots"] == s.WIDTH


def test_recheck_archived_window_and_collapsed_gap(store):
    samples(store, [0, 1, s.WIDTH])
    samples(store, [s.WIDTH * 4])
    with store.db(True) as db:
        first, history = s.archives(db, SLOT + 4 * s.WIDTH, SLOT + 4 * s.WIDTH)
        assert first == SLOT and all(r["raw_rechecked"] for r in history)
        assert [r["windows"] for r in history] == [1, 1, 2]
        assert [r["missing"] for r in history] == [1438, 1439, 2880]
        db.execute("DELETE FROM observations_health WHERE slot=?", (SLOT + 1,))
        with pytest.raises(ValueError, match="retained history"):
            s.archives(db, SLOT + 4 * s.WIDTH, SLOT + 4 * s.WIDTH)


def test_expired_window_retains_only_summary(store):
    samples(store, [0, s.WIDTH])
    monitor.sample(store, "second", "available", START + 10 * monitor.SPAN)
    with store.db() as db:
        _, history = s.archives(db, SLOT + 10 * s.WIDTH, SLOT + 10 * s.WIDTH)
        assert history[0]["samples"] == 1 and not history[0]["raw_rechecked"]
        assert history[-1]["windows"] == 8 and history[-1]["samples"] == 0


@pytest.mark.parametrize(
    "defect", ["future", "wrong slot", "bad archive", "broken anchor"]
)
def test_invalid_monitor_records_fail_closed(store, defect, monkeypatch, capsys):
    samples(store, [0, s.WIDTH])
    monkeypatch.setattr(s.time, "time", lambda: END + (1 if defect == "future" else 20))
    with store.db(True) as db:
        if defect == "wrong slot":
            db.execute("UPDATE observations_health SET recorded=recorded-120")
        elif defect == "bad archive":
            db.execute("UPDATE events SET detail=json_set(detail,'$.missing',0)")
        elif defect == "broken anchor":
            db.execute("UPDATE settings SET value=value+1 WHERE key='monitor_start'")
    assert s.main(["--root", str(store.root)]) == 2
    assert json.loads(capsys.readouterr().out) == {"error": "ValueError"}


def test_explicit_directory_with_missing_and_corrupt_backup(store, tmp_path):
    parent = tmp_path / "snapshots"
    parent.mkdir()
    assert (
        s.report(store.root, parent)["backup"]["latest_check"]
        == "no matching log entry"
    )
    path = backup.backup(store, parent)
    store.event("backup", str(parent / ".." / path.name))
    item = s.report(store.root, parent)["backup"]
    assert item["latest_check"] == "verified" and item["snapshot"] == path.name
    assert item["manifest_sha256"] == sha(path / "manifest.json")
    (path / "state.sqlite").write_bytes(b"damaged")
    with pytest.raises(ValueError):
        s.report(store.root, parent)


def test_active_budget_filters_prior_samples_and_replaces_legacy_cursor(store):
    plan = campaigns.read_plan(ROOT / "config/return_campaign.json")
    result = campaigns.register(store, plan)
    campaigns.transition(
        store, result["id"], "resume", "isolated test", result["revision"]
    )
    with store.db(True) as db:
        stamp = db.execute("SELECT recorded FROM current_campaigns").fetchone()[0]
        rows = [dict(cpu=95, memory=92, free=1, recorded=stamp + d) for d in (-1, 1)]
        records = [{"tic": 8989778}]
        digest = identity(records)
        db.execute(
            "INSERT INTO inventory VALUES(8989778,?,?,?)",
            (digest, stamp, encode(records)),
        )
        db.execute(
            "INSERT INTO cursors VALUES(8989778,?,?,?,0,NULL)",
            (digest, stamp, stamp + 86400),
        )
        limits, hosts = s.campaigns_and_sync(db, rows, stamp + 5)
        assert limits[0]["samples"] == limits[0]["cpu_at_or_above"] == 1
        assert limits[0]["memory_at_or_above"] == limits[0]["below_reserve"] == 1
        assert sum(r["source"] == "caom_cursors" for r in hosts) == 3
        assert [r["tic"] for r in hosts if r["snapshot_verified"]] == [8989778]
        db.execute("UPDATE inventory SET records='[]'")
        with pytest.raises(ValueError, match="legacy snapshot"):
            s.campaigns_and_sync(db, rows, stamp + 5)


def test_stopped_store_never_synthesizes_closed_window(monkeypatch, store):
    samples(store, [0])
    with store.db(True) as db:
        db.execute(
            "INSERT INTO integrity_runs(checked,bad,detail) VALUES(?,0,'[]')",
            (START + 90,),
        )
    monkeypatch.setattr(s.time, "time", lambda: END + 2)
    report = s.report(store.root)
    assert report["closure_pending"] and not report["archived"]
    assert report["trailing"]["samples"] == 1 and report["trailing"]["missing"] == 1439
    cadence = report["trailing"]["audit_cadence_through_capture"]
    assert cadence["last_in_span_utc"] == s.utc(START + 90)
    assert cadence["longest_without_audit_s"] == monitor.SPAN - 88
    assert not report["recent_heartbeat"]


def test_manifest_symlink_rejected(store, tmp_path):
    parent = tmp_path / "backups"
    path = backup.backup(store, parent)
    manifest = path / "manifest.json"
    destination = tmp_path / "manifest.json"
    manifest.rename(destination)
    manifest.symlink_to(destination)
    with pytest.raises(ValueError):
        s.report(store.root, parent)
