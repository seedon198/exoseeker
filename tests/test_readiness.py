"""Audit only disposable stores and artificial archived-study summaries."""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from exoseeker import pipeline
from exoseeker.store import Store, sha

with pytest.MonkeyPatch.context() as imports:
    imports.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from scripts import readiness as check


def generation(path):
    return {
        p.name: (p.stat().st_mtime_ns, sha(p)) for p in path.iterdir() if p.is_file()
    }


def test_offline_audit_includes_uncheckpointed_wal_and_writes_nothing(tmp_path, capsys):
    s = Store(tmp_path / "scratch")
    with s.db() as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("INSERT INTO settings VALUES('pause','1')")
        writer.execute(
            "INSERT INTO events(time,action,detail) VALUES(1,'private','sentinel')"
        )
        assert (s.root / "state.sqlite-wal").stat().st_size > 0
        before = generation(s.root)
        assert check.main(["--root", str(s.root)]) == 0
        raw = capsys.readouterr().out
        value = json.loads(raw)
        assert generation(s.root) == before
        assert value["operation"]["paused"]
        assert value["catalogs"]["completed_reports"] == 0
        assert value["rolling_48h"]["observed"] == 0
        assert value["validation"]["secondary_warning"]["criterion"] == "unavailable"
        assert "sentinel" not in raw and "passed" not in raw and "approved" not in raw
        assert value["unverified_manual_gates"]
        with check.private_view(s.root) as view:
            with pytest.raises(PermissionError):
                view.set("permission", "bad")
            with view.db() as db, pytest.raises(sqlite3.OperationalError):
                db.execute("DELETE FROM settings")


def test_store_changed_during_capture(tmp_path, monkeypatch):
    s = Store(tmp_path / "scratch")
    copy = check.shutil.copyfile

    def mutate(src, dst):
        copy(src, dst)
        s.set("clock", "updated")

    monkeypatch.setattr(check.shutil, "copyfile", mutate)
    with pytest.raises(OSError, match="changed"):
        check.audit(s.root)


def test_does_not_repair_corrupt_job(tmp_path, capsys):
    s = Store(tmp_path / "scratch")
    job = pipeline.schedule(s, 100100827, [2])
    with s.db(True) as db:
        db.execute(
            "UPDATE jobs SET state='completed',digest=? WHERE id=?", ("0" * 64, job)
        )
    before = generation(s.root)
    assert check.main(["--root", str(s.root)]) == 2
    out = json.loads(capsys.readouterr().out)
    assert out["integrity"]["issue_count"] > 0 and "validation" not in out
    assert generation(s.root) == before


def test_refuses_missing_or_unmigrated_state(tmp_path, capsys):
    root = tmp_path / "never"
    assert check.main(["--root", str(root)]) == 2
    assert not root.exists() and "error" in json.loads(capsys.readouterr().out)
    (root / "objects").mkdir(parents=True)
    (root / "state.sqlite").write_bytes(b"")
    before = generation(root)
    assert check.main(["--root", str(root)]) == 2
    assert generation(root) == before


@pytest.mark.parametrize(
    "slots,expected",
    [
        ([], (0, 0, 0, 1440)),
        ([20, 21, 24, 26], (6, 3, 3, 1430)),
        ([29], (0, 0, 0, 1439)),
        ([30], (0, 0, 0, 1439)),
        ([28, 30], (1, 1, 1, 1437)),
        (range(-1409, 31), (0, 0, 0, 0)),
    ],
)
def test_gap_blocks_exclude_open_slot(tmp_path, slots, expected):
    s = Store(tmp_path / "slots")
    with s.db(True) as db:
        db.executemany(
            "INSERT INTO observations_health VALUES(?,?,'test','available',0,0,0,1,1,1,1,NULL,NULL)",
            [(slot, slot * 120 + 1) for slot in slots],
        )
        now = 30 * 120 + 2
        health = check.api.monitor.summary(db, now)
        window = check.coverage(db, health)
    assert window["observed"] == len(slots)
    assert (
        window["missing_since_first"],
        window["gap_count"],
        window["longest_gap_slots"],
        window["outside_observed_span_or_pending"],
    ) == expected


def test_checked_conflicts_missing_and_partial_reports():
    checks = [
        dict(source=n, snapshot="digest", error=None) for n in check.catalogs.FIELDS
    ]
    complete = dict(checks=checks, checked=100, status="Conflicting catalog labels")
    broken = dict(complete, checks=checks[1:], status="Incomplete verification")
    reports = [dict(tic=1, catalog=c) for c in (None, complete, complete, broken)]
    result = check.catalog_coverage(reports)
    assert result["conflict_tics"] == [1] and result["conflicting_reports"] == 2
    assert result["all_sources"] == 2 and result["unchecked"] == 1
    assert result["partial_or_invalid"] == 1 and result["missing_or_failed"]["PS"] == 2
    assert result["last_checked_utc"] == datetime.fromtimestamp(100, UTC).isoformat()


@pytest.mark.parametrize(
    "eb,planet,matched,recorded,expected",
    [
        (1, 1, 4, False, "not met"),
        (1, 0, 0, False, "not met"),
        (1, 0, 2, True, "met"),
        (0, 0, 3, False, "not met"),
        (1, 1, 4, True, "invalid evidence"),
    ],
)
def test_frozen_criterion_includes_harm_to_planets(
    eb, planet, matched, recorded, expected
):
    study = dict(
        id="fixture",
        report=dict(
            cohort="evaluation",
            criterion_met=recorded,
            metrics={
                "EB": dict(new_warnings=dict(n=eb, total=4)),
                "planet": dict(
                    new_warnings=dict(n=planet, total=4), matched=dict(n=matched)
                ),
            },
        ),
    )
    assert check.secondary_warning(study)["criterion"] == expected


def test_closed_window_counts_are_separate_from_current_slots(tmp_path):
    s = Store(tmp_path / "windows")
    with s.db(True) as db:
        db.executemany(
            "INSERT INTO observations_health VALUES(?,?,'test','available',0,0,0,1,1,1,1,NULL,NULL)",
            [(1, 121), (1441, 1441 * 120 + 1)],
        )
        now = 1441 * 120 + 2
        check.api.monitor.archive_windows(db, 1441, now)
        window = check.coverage(db, check.api.monitor.summary(db, now))
    assert window["observed"] == 1 and window["missing_since_first"] == 0
    assert window["last_closed"]["expected"] == 1440
    assert window["last_closed"]["missing"] == 1439


def test_missing_external_study_fails_without_changing_store(tmp_path, capsys):
    s = Store(tmp_path / "store")
    before = generation(s.root)
    assert check.audit(s.root)["validation"]["primary_shape"] == {
        "criterion": "not requested"
    }
    supplied = tmp_path / "missing-study"
    assert check.main(["--root", str(s.root), "--shape-study", str(supplied)]) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["error"] and "validation" not in report
    assert not supplied.exists() and generation(s.root) == before


def test_optional_verified_shape_study_stays_out_of_operational_counts(tmp_path):
    import os

    study = os.getenv("EXOSEEKER_BLIND")
    if not study:
        pytest.skip("Requires original shape study")
    store = Store(tmp_path / "store")
    result = check.audit(store.root, Path(study))
    item = result["validation"]["primary_shape"]
    assert result["operation"]["stars"] == 0 and result["validation"]["attached"] == []
    assert result["validation"]["secondary_warning"]["criterion"] == "unavailable"
    assert item["verified_products"] == 24 and item["unresolved"] == 4
    assert item["matched_binaries_without_warning"] == 5
    assert item["new_planet_warnings"] == 0 and item["new_binary_warnings"] == 1
    assert item["criterion"] == "met" and result["unverified_manual_gates"]
