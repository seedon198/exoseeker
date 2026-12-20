"""Report local validation evidence. No repair, approval, service or launch action."""

import argparse
import json
import shutil
import sqlite3
import sys
import tempfile
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from exoseeker import api, catalogs
from exoseeker.store import Store, encode, sha

GATES = [
    "Owner review of feasibility and explicit approval of a versioned campaign",
    "Independent host splits, population sensitivity and false-positive budget",
    "Source localization, conflicting catalogs and independent literature review",
    "48-hour unattended operation, service restart and resource-limit review",
    "Power interruption and verified restore from independent storage",
]


class AuditStore(Store):
    """Use the Store readers without invoking creation, migrations or repair."""

    def __init__(self, root, private_db):
        self.root = root
        self.objects = root / "objects"
        self.path = private_db

    @contextmanager
    def db(self, write=False):
        if write:
            raise PermissionError("Read-only audit")
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            yield db

    def artifact(self, digest):
        path = super().artifact(digest)
        if path.is_symlink():
            raise ValueError("Unexpected evidence link")
        return path


def _generation(root):
    """A busy or rollback-journal store must be retried, never partially read."""
    journal = root / "state.sqlite-journal"
    if journal.is_symlink() or journal.exists():
        raise OSError("Rollback journal present")
    files = {}
    for name in ("state.sqlite", "state.sqlite-wal"):
        p = root / name
        if p.is_symlink():
            raise ValueError("Unexpected store link")
        if name.endswith("-wal") and not p.exists():
            continue
        if not p.is_file():
            raise ValueError("No regular state database")
        stat = p.stat()
        files[name] = (stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
    return files


@contextmanager
def private_view(root):
    # Opening a WAL database directly can create or change -shm even in
    # mode=ro. Let SQLite rebuild the index only inside a private directory.
    root = Path(root).resolve(strict=True)
    if (root / "objects").is_symlink() or not (root / "objects").is_dir():
        raise ValueError("Missing store objects")
    with tempfile.TemporaryDirectory(prefix="exo-readiness-") as path:
        temp = Path(path).resolve()
        generation = _generation(root)
        for name in generation:
            shutil.copyfile(root / name, temp / name)
        if (
            generation != _generation(root)
            or any(sha(root / n) != sha(temp / n) for n in generation)
            or generation != _generation(root)
        ):
            raise OSError("Store changed during capture. Retry the audit.")
        yield AuditStore(root, temp / "state.sqlite")


def _utc(value):
    return (
        datetime.fromtimestamp(value, UTC).isoformat(timespec="seconds")
        if value is not None
        else None
    )


def coverage(db, health):
    """Measure slot coverage, excluding the current slot if it is still open."""
    interval = health["interval_s"]
    target = health["target_samples"]
    end = int(datetime.fromisoformat(health["as_of"]).timestamp() // interval)
    slots = [
        r[0]
        for r in db.execute(
            "SELECT slot FROM observations_health WHERE slot BETWEEN ? AND ? ORDER BY slot",
            (end - target + 1, end),
        )
    ]
    # Gaps before the first retained observation cannot be attributed to downtime.
    gaps = []
    if slots:
        stop = end + int(slots[-1] == end)
        gaps = [b - a - 1 for a, b in zip(slots, slots[1:] + [stop]) if b > a + 1]
    if len(slots) != health["samples"] or sum(gaps) != health["missing_since_first"]:
        raise ValueError("Inconsistent monitoring samples")
    previous = health["previous"]
    return dict(
        slot_seconds=interval,
        target=target,
        observed=len(slots),
        fraction_of_target=round(len(slots) / target, 4),
        missing_since_first=sum(gaps),
        gap_count=len(gaps),
        longest_gap_slots=max(gaps, default=0),
        outside_observed_span_or_pending=target - len(slots) - sum(gaps),
        first_utc=_utc(health["first"]),
        last_utc=_utc(health["last"]),
        instances=health["instances"],
        issue_slots=health["issues"],
        limited_slots=health["limited"],
        integrity_alerts=health["audit_alerts"],
        last_closed=(
            {
                k: previous[k]
                for k in (
                    "expected",
                    "samples",
                    "missing",
                    "instances",
                    "issues",
                    "limited",
                    "audit_alerts",
                )
            }
            | dict(start_utc=_utc(previous["start"]), end_utc=_utc(previous["end"]))
            if previous
            else None
        ),
    )


def catalog_coverage(reports):
    required = set(catalogs.FIELDS)
    complete = absent = 0
    conflicts = []
    checked = []
    missing = {name: 0 for name in required}
    for report in reports:
        check = report.get("catalog")
        if not check:
            absent += 1
            check = {}
        if check.get("checked") is not None:
            checked.append(check["checked"])
        rows = check.get("checks", [])
        good = {c["source"] for c in rows if not c.get("error") and c.get("snapshot")}
        for name in required - good:
            missing[name] += 1
        if (
            good == required
            and len(rows) == len(required)
            and check.get("checked") is not None
            and check.get("status")
            not in (None, "Catalog integrity failure", "Incomplete verification")
        ):
            complete += 1
        if check.get("status") == "Conflicting catalog labels":
            conflicts.append(report["tic"])
    return dict(
        completed_reports=len(reports),
        all_sources=complete,
        unchecked=absent,
        partial_or_invalid=len(reports) - complete - absent,
        missing_or_failed=missing,
        conflicting_reports=len(conflicts),
        conflict_tics=sorted(set(conflicts)),
        last_checked_utc=_utc(max(checked, default=None)),
    )


def secondary_warning(study):
    """Recheck the frozen prospective endpoint without fitting or changing flags."""
    if not study:
        return dict(criterion="unavailable")
    if study.get("error"):
        return dict(criterion="invalid evidence")
    report = study["report"]
    metrics = report["metrics"]
    eb = metrics["EB"]["new_warnings"]
    planet = metrics["planet"]["new_warnings"]
    matched = metrics["planet"]["matched"]["n"]
    met = bool(eb["n"] and matched and not planet["n"])
    if (
        report["cohort"] != "evaluation"
        or eb["total"] != 4
        or planet["total"] != 4
        or not 0 <= eb["n"] <= 4
        or not 0 <= planet["n"] <= matched <= 4
        or met is not report["criterion_met"]
    ):
        return dict(criterion="invalid evidence")
    return dict(
        criterion="met" if met else "not met",
        new_binary_warnings=eb["n"],
        new_planet_warnings=planet["n"],
        matched_planets=matched,
        hosts_per_class=4,
        record=study["id"],
    )


def primary_shape(folder):
    """An external, fixed study is independent of the dashboard's job counts."""
    if folder is None:
        return dict(criterion="not requested")
    if __name__ == "__main__" and not __package__:
        # Allow the documented python scripts/readiness.py form as well as -m.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from experiments.blind.evaluate_audit import verify

    result = verify(folder)
    eb = result["metrics"]["EB"]
    planet = result["metrics"]["planet"]
    return dict(
        criterion="met" if result["criterion_met"] else "not met",
        scope="Experimental review warning only, separate from the operational worker",
        report_sha256=result["report_sha256"],
        verified_products=result["measurements"],
        hosts_per_evaluation_class=eb["matched"]["total"],
        matched_binaries=eb["matched"]["n"],
        matched_planets=planet["matched"]["n"],
        new_binary_warnings=eb["new_warnings"]["n"],
        new_planet_warnings=planet["new_warnings"]["n"],
        matched_binaries_without_warning=eb["matched"]["n"] - eb["after"]["n"],
        unresolved=eb["unresolved"]["n"] + planet["unresolved"]["n"],
    )


def audit(root, shape_study=None):
    result = dict(
        schema="exoseeker.readiness.v1",
        scope="validation evidence only",
        unverified_manual_gates=GATES,
    )
    with private_view(root) as store:
        issues = store.verify(repair=False)
        result["integrity"] = dict(issue_count=len(issues))
        if issues:
            return result
        state = api.status(store)
        with store.db() as db:
            window = coverage(db, state["monitoring"])
            schema = db.execute("PRAGMA user_version").fetchone()[0]
        reports = [r for r in state["reports"] if r["state"] == "completed"]
        studies = state["studies"]
        trial = state["calibration"].get("report") or {}
        campaigns = state["campaigns"]
        result.update(
            as_of_utc=state["monitoring"]["as_of"],
            version=state["version"],
            database_schema=schema,
            operation=dict(
                mode=state["mode"],
                worker=state["worker"],
                paused=state["paused"],
                ai_requests=state["ai_requests"],
                stars=state["stars"],
                observations=state["observations"],
                jobs=state["jobs"],
                archive_errors=sum(bool(r["error"]) for r in state["archive"]),
                last_sync_utc=_utc(state["last_sync"]),
                last_backup_utc=_utc(state["last_backup"]),
                backup_failures=state["backups"]["failures"],
                active_validation_campaigns=sum(
                    c["state"] == "active" for c in campaigns
                ),
                campaign_error=bool(state["campaign_error"]),
            ),
            rolling_48h=window,
            catalogs=catalog_coverage(reports),
            validation=dict(
                attached=sorted(k for k, d in studies.items() if not d.get("error")),
                invalid=sorted(k for k, d in studies.items() if d.get("error")),
                secondary_warning=secondary_warning(studies.get("prospective")),
                primary_shape=primary_shape(shape_study),
                development_trials=dict(
                    completed=trial.get("completed"),
                    total=trial.get("total"),
                    state=state["calibration"]["state"],
                ),
            ),
        )
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data"))
    parser.add_argument(
        "--shape-study",
        type=Path,
        help="Verify the original primary-shape study folder separately",
    )
    args = parser.parse_args(argv)
    try:
        result = audit(args.root, args.shape_study)
        print(encode(result))
        return 2 if result["integrity"]["issue_count"] else 0
    except (
        OSError,
        sqlite3.Error,
        RuntimeError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
    ) as exc:
        print(
            json.dumps(
                dict(
                    scope="validation evidence only",
                    error=type(exc).__name__,
                    unverified_manual_gates=GATES,
                )
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
