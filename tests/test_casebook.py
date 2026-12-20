import hashlib
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from exoseeker import casebook
from exoseeker.backup import backup, restore
from exoseeker.pipeline import schedule
from exoseeker.store import Store, identity

ENTRY = dict(
    revision=0,
    stage="investigating",
    note="Test only\nCheck <independent> photometry",
    reference="Citation & section §2",
    evidence_id=identity("test evidence"),
)


def complete(store, run):
    data = b"local casebook test only"
    digest = hashlib.sha256(data).hexdigest()
    store.artifact(digest).write_bytes(data)
    with store.db(True) as db:
        db.execute(
            "UPDATE jobs SET state='completed',digest=? WHERE id=?", (digest, run)
        )


@pytest.fixture()
def control(tmp_path):
    store = Store(tmp_path / "fixture")
    run = schedule(store, 100100827, [2])
    complete(store, run)
    return store, run


def test_lazy_atomic_install(control):
    store, run = control
    with store.db() as db:
        db.execute("PRAGMA query_only=ON")
        assert casebook.summary(db, run) == dict(
            revision=0, stage="detected", history=[], evidence_id=None
        )
        assert casebook.invalid(db) == []
        with pytest.raises(RuntimeError):
            casebook.append(db, run, **ENTRY)
    with pytest.raises(RuntimeError, match="interrupt"), store.db(True) as db:
        casebook.append(db, run, **ENTRY)
        raise RuntimeError("interrupt before first commit")
    with store.db() as db:
        assert not db.execute(
            "SELECT 1 FROM sqlite_master WHERE name GLOB 'casebook*'"
        ).fetchall()
        assert db.execute("PRAGMA user_version").fetchone()[0] == 13


def test_requires_pinned_completed_report(control):
    store, run = control
    queued = schedule(store, 100100827, [2, 3])
    with store.db(True) as db:
        for key in [queued, "f" * 64]:
            with pytest.raises(KeyError):
                casebook.summary(db, key)
            with pytest.raises(KeyError):
                casebook.append(db, key, **ENTRY)
        db.execute(
            "UPDATE runs SET manifest=replace(manifest,'development','injection') WHERE id=?",
            (run,),
        )
        with pytest.raises(casebook.IntegrityError):
            casebook.append(db, run, **ENTRY)


@pytest.mark.parametrize(
    "changes",
    [
        {"revision": -1},
        {"revision": True},
        {"revision": 0.0},
        {"stage": "confirmed"},
        {"stage": "submitted"},
        {"stage": "published"},
        {"stage": "approved"},
        {"note": "\n\t\u200b "},
        {"note": "a" * 2001},
        {"note": "reason\0hidden"},
        {"note": None},
        {"reference": "b" * 401},
        {"reference": "\ud800"},
        {"reference": 5},
        {"evidence_id": "g" * 64},
        {"evidence_id": ""},
    ],
)
def test_reject_invalid_actions(control, changes):
    store, run = control
    with store.db(True) as db:
        with pytest.raises(ValueError):
            casebook.append(db, run, **(ENTRY | changes))
        assert casebook.summary(db, run)["revision"] == 0


def test_reversals_are_private_ordered_and_restorable(control, tmp_path):
    store, run = control
    second = schedule(store, 100100827, [2, 3])
    complete(store, second)
    with store.db(True) as db:
        db.execute(
            "INSERT INTO reviews(run,action,note,created) VALUES(?,'note','original',1)",
            (run,),
        )
        original = db.execute("SELECT * FROM runs ORDER BY id").fetchall()
        for rev, stage in enumerate(
            ("false_positive", "investigating", *casebook.STAGES)
        ):
            entry = ENTRY | dict(
                revision=rev,
                stage=stage,
                note="é" * 2000,
                reference="" if rev == 0 else "x" * 400,
                evidence_id=identity(rev),
            )
            result = casebook.append(db, run, **entry)
            assert result["stage"] == stage
            assert result["revision"] == rev + 1
            assert result["evidence_id"] == entry["evidence_id"]
            event = result["history"][-1]
            assert event == entry | dict(revision=rev + 1, created=event["created"])
            assert event["created"] > 0
        assert casebook.summary(db, second)["revision"] == 0
        other = casebook.append(db, second, **ENTRY)
        assert other["history"][0]["note"] == ENTRY["note"]
        assert casebook.invalid(db) == []
    snapshot = backup(store, tmp_path / "copies", record=False)
    restored = Store(restore(snapshot, tmp_path / "restored"))
    with restored.db() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 13
        assert db.execute("SELECT * FROM runs ORDER BY id").fetchall() == original
        assert list(map(tuple, db.execute("SELECT run,note FROM reviews"))) == [
            (run, "original")
        ]
        assert casebook.summary(db, run) == result
        assert casebook.summary(db, second) == other
        assert [e["revision"] for e in result["history"]] == list(
            range(1, result["revision"] + 1)
        )
        db.row_factory = None
        assert casebook.invalid(db) == []


def test_two_tabs_can_only_commit_one_revision(control):
    store, run = control
    both_open = Barrier(2, timeout=10)

    def save(note):
        with store.db() as db:
            revision = casebook.summary(db, run)["revision"]
        both_open.wait()
        try:
            with store.db(True) as db:
                casebook.append(db, run, **(ENTRY | dict(revision=revision, note=note)))
                return note
        except casebook.Conflict:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        saved = list(pool.map(save, ("first tab", "second tab")))
    with store.db(True) as db:
        assert saved.count(None) == 1
        history = casebook.summary(db, run)["history"]
        assert len(history) == 1 and history[0]["note"] in saved
        with pytest.raises(casebook.Conflict):
            casebook.append(db, run, **(ENTRY | dict(revision=2)))


def test_reject_sql_replacement_and_log_damage(control):
    store, run = control
    with store.db(True) as db:
        casebook.append(db, run, **ENTRY)
        casebook.append(db, run, **(ENTRY | dict(revision=1)))
        for edit in (
            "DELETE FROM casebook_v1",
            "UPDATE casebook_v1 SET note='tampered'",
            "INSERT OR REPLACE INTO casebook_v1 SELECT * FROM casebook_v1",
        ):
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(edit)
        assert not casebook.invalid(db)
        # Simulate corruption despite the append-only guards. Rehashing
        # only the first row must still break the next link.
        first = casebook.summary(db, run)["history"][0] | dict(note="altered")
        trigger = db.execute(
            "SELECT sql FROM sqlite_master WHERE name='casebook_v1_update'"
        ).fetchone()[0]
        db.execute("DROP TRIGGER casebook_v1_update")
        assert casebook.invalid(db)
        db.execute(
            "UPDATE casebook_v1 SET note=?,digest=? WHERE revision=1",
            (first["note"], identity(["exoseeker.casebook.v1", run, None, first])),
        )
        db.execute(trigger)
        assert casebook.invalid(db) == [f"casebook {run}"]
        with pytest.raises(casebook.IntegrityError):
            casebook.summary(db, run)
        with pytest.raises(casebook.IntegrityError):
            casebook.append(db, run, **(ENTRY | dict(revision=2)))


def test_report_repair_preserves_history_and_head_corruption_fails(control):
    store, run = control
    with store.db(True) as db:
        saved = casebook.append(db, run, **ENTRY)
        db.execute("UPDATE jobs SET state='queued' WHERE id=?", (run,))
        assert not casebook.invalid(db)
        with pytest.raises(KeyError):
            casebook.summary(db, run)
        db.execute("UPDATE jobs SET state='completed' WHERE id=?", (run,))
        assert casebook.summary(db, run) == saved
        db.execute("DELETE FROM casebook_v1_heads")
        assert casebook.invalid(db) == [f"casebook {run}"]
        with pytest.raises(casebook.IntegrityError):
            casebook.summary(db, run)
