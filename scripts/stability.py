"""Audit retained worker telemetry offline. No automatic acceptance decision."""

import argparse
import json
import re
import sqlite3
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from exoseeker import backup, inventory, monitor
from exoseeker.pipeline import CONTROLS
from exoseeker.store import encode, identity

if __package__:
    from .mirror_backup import inspect_snapshot
    from .readiness import private_view
else:  # Invoked directly from the checkout.
    from mirror_backup import inspect_snapshot
    from readiness import private_view

STEP = monitor.INTERVAL
WIDTH = monitor.SPAN // STEP
BREAKS = {"worker started", "worker stopped", "restored", "pause", "resume"}
TRACK = BREAKS | {
    "backup",
    "backup failure",
    "campaign scheduler error",
    "catalog failure",
    "integrity alert",
    "restore needed",
    "invalidated",
}


def utc(t):
    return datetime.fromtimestamp(t, UTC).isoformat() if t is not None else None


def metrics(db, low, high):
    """Recompute each monitor counter for a half-open range of slots."""
    samples = db.execute(
        """SELECT count(*) samples, count(DISTINCT instance) instances,
          count(*) FILTER (WHERE failed>0 OR expired>0) issues,
          count(*) FILTER (WHERE state!='available') limited, max(rss) rss_peak
          FROM observations_health WHERE slot>=? AND slot<?""",
        (low, high),
    ).fetchone()
    audits = db.execute(
        """SELECT count(*) audits, count(*) FILTER (WHERE bad>0) audit_alerts
           FROM integrity_runs WHERE checked>=? AND checked<?""",
        (low * STEP, high * STEP),
    ).fetchone()
    return dict(samples) | dict(audits) | {"missing": high - low - samples["samples"]}


def archives(db, anchor, end):
    """Reconcile all fixed windows, including runs of empty windows after sleep."""
    first = last = None
    details = []
    oldest, newest = db.execute(
        "SELECT min(slot),max(slot) FROM observations_health"
    ).fetchone()
    # Expiry is driven by the most recent sample, even on a stopped store.
    cutoff = newest - monitor.DAYS * 86400 // STEP if newest is not None else None
    for recorded, raw in db.execute(
        "SELECT time,detail FROM events WHERE action='monitoring window' ORDER BY id"
    ):
        row = json.loads(raw)
        if not isinstance(row, dict) or any(
            type(row[k]) is not int or row[k] < 0
            for k in (
                "start",
                "end",
                "expected",
                "samples",
                "missing",
                "instances",
                "issues",
                "limited",
                "audits",
                "audit_alerts",
            )
        ):
            raise ValueError("Invalid monitoring counters")
        low, high = row["start"] // STEP, row["end"] // STEP
        size = high - low
        count = row["samples"]
        if (
            row["interval_s"] != STEP
            or row["start"] % STEP
            or row["end"] % STEP
            or size < WIDTH
            or size % WIDTH
            or (size > WIDTH and count)
            or high > end
            or recorded < row["end"]
            or (last is not None and low != last)
            or size != row["expected"]
            or count + row["missing"] != size
            or not (int(bool(count)) <= row["instances"] <= count)
            or max(row["issues"], row["limited"]) > count
            or row["audit_alerts"] > row["audits"]
            or (count and (type(row["rss_peak"]) is not int or row["rss_peak"] <= 0))
            or (not count and row["rss_peak"] is not None)
        ):
            raise ValueError("Inconsistent monitoring history")
        if first is None:
            first = low
        last = high
        retained = cutoff is not None and low > cutoff
        actual = metrics(db, low, high)
        # Audit records outlive raw sampling history.
        keys = actual.keys() if retained else ("audits", "audit_alerts")
        if any(actual[k] != row[k] for k in keys):
            raise ValueError("Archived window differs from retained history")
        details.append(
            dict(
                start_utc=utc(row["start"]),
                end_utc=utc(row["end"]),
                windows=size // WIDTH,
                samples=count,
                missing=row["missing"],
                instances=row["instances"],
                limited=row["limited"],
                issues=row["issues"],
                audits=row["audits"],
                audit_alerts=row["audit_alerts"],
                rss_peak=row["rss_peak"],
                raw_rechecked=retained,
            )
        )
    if (
        (newest is not None and newest >= anchor + WIDTH)
        or (details and last != anchor)
        or (oldest is not None and oldest < (first if details else anchor))
    ):
        raise ValueError("Broken window sequence")
    return first if details else anchor, details


def audit_cadence(db, low, now):
    """Bounded by the observed interval. No imputation for checks outside it."""
    stamps = [
        r[0]
        for r in db.execute(
            "SELECT checked FROM integrity_runs WHERE checked>=? AND checked<=? ORDER BY checked",
            (low * STEP, now),
        )
    ]
    edges = [low * STEP, *stamps, now]
    return dict(
        intended_period_s=monitor.AUDIT_PERIOD,
        last_in_span_utc=utc(stamps[-1]) if stamps else None,
        longest_without_audit_s=round(max(b - a for a, b in zip(edges, edges[1:])), 3),
    )


def trailing(db, first, now):
    """Only closed slots count. A restart inside a populated slot can be invisible in samples."""
    high = int(now // STEP)
    low = max(first, high - WIDTH)
    counts = metrics(db, low, high)
    rows = list(
        db.execute(
            "SELECT * FROM observations_health WHERE slot>=? ORDER BY slot", (low,)
        )
    )
    if any(
        r["slot"] != int(r["recorded"] // STEP)
        or r["recorded"] > now
        or not r["instance"]
        or not 0 <= r["memory"] <= 100
        or not 0 <= r["cpu"] <= 100
        or min(r["free"], r["failed"], r["expired"]) < 0
        or r["rss"] <= 0
        for r in rows
    ):
        raise ValueError("Invalid health reading")
    current = rows.pop() if rows and rows[-1]["slot"] == high else None
    events = Counter()
    start = low
    for stamp, action in db.execute(
        "SELECT time,action FROM events WHERE time>=? AND time<=?",
        (low * STEP, now),
    ):
        if action in TRACK:
            events[action] += 1
        if action in BREAKS:
            # Discard a partially observed slot on either side of a stop or start.
            start = max(start, int(stamp // STEP) + 1)
    gaps = []
    cursor = low
    previous = None
    switches = 0
    for r in rows:
        slot = r["slot"]
        if slot > cursor:
            gaps.append((cursor, slot))
            start = max(start, slot)
        if previous is not None and previous != r["instance"]:
            switches += 1
            start = max(start, slot)
        if r["state"] != "available" or r["failed"] or r["expired"]:
            start = max(start, slot + 1)
        cursor, previous = slot + 1, r["instance"]
    if cursor < high:
        gaps.append((cursor, high))
        start = max(start, high)
    if sum(b - a for a, b in gaps) != counts["missing"]:
        raise ValueError("Unreconciled gaps")
    if current and (
        current["state"] != "available" or current["failed"] or current["expired"]
    ):
        start = high + 1
    elif current and current["instance"] != previous:
        start = max(start, high)
    # Integrity failures, abandoned claims and failed retries can resolve
    # between samples and still warrant review.
    for (stamp,) in db.execute(
        """SELECT checked FROM integrity_runs WHERE bad>0 AND checked>=? AND checked<=?
           UNION ALL SELECT finished FROM attempts
           WHERE outcome!='completed' AND finished>=? AND finished<=?""",
        (low * STEP, now, low * STEP, now),
    ):
        start = max(start, int(stamp // STEP) + 1)
    attempts = dict(
        db.execute(
            """SELECT outcome,count(*) FROM attempts WHERE finished>=? AND finished<?
           GROUP BY outcome""",
            (low * STEP, high * STEP),
        )
    )
    streak = max(0, high - start)
    return dict(
        start_utc=utc(low * STEP),
        end_utc=utc(high * STEP),
        current_slot_observed=current is not None,
        before_monitor_start=WIDTH - (high - low),
        **counts,
        gaps=[
            dict(start_utc=utc(a * STEP), end_utc=utc(b * STEP), slots=b - a)
            for a, b in gaps
        ],
        instance_changes=switches,
        events_through_capture=dict(events),
        audit_cadence_through_capture=audit_cadence(db, low, now),
        finished_attempts=attempts,
        peak_cpu_percent=max((r["cpu"] for r in rows), default=None),
        peak_memory_percent=max((r["memory"] for r in rows), default=None),
        free_min_bytes=min((r["free"] for r in rows), default=None),
        clean_sample_streak=streak,
        remaining_slots=WIDTH - streak,
        earliest_full_streak_end_utc=utc((start + WIDTH) * STEP)
        if current or rows
        else None,
    ), rows


def campaigns_and_sync(db, rows, now):
    limits = []
    paged = set()
    for key, raw, activated in db.execute(
        "SELECT id,plan,recorded FROM current_campaigns WHERE state='active' ORDER BY id"
    ):
        plan = json.loads(raw)
        budget = plan["budget"]
        active = [r for r in rows if r["recorded"] >= activated]
        paged.update(t["tic"] for t in plan["targets"])
        limits.append(
            dict(
                campaign=key,
                since_utc=utc(activated),
                samples=len(active),
                budget=budget,
                cpu_at_or_above=sum(r["cpu"] >= budget["cpu_percent"] for r in active),
                memory_at_or_above=sum(
                    r["memory"] >= budget["memory_percent"] for r in active
                ),
                below_reserve=sum(
                    r["free"] < budget["reserve_mb"] * 2**20 for r in active
                ),
            )
        )
    hosts = []
    for tic in sorted(paged | set(map(int, CONTROLS))):
        table = "caom_cursors" if tic in paged else "cursors"
        cursor = db.execute(f"SELECT * FROM {table} WHERE tic=?", (tic,)).fetchone()
        success = cursor["success"] if cursor else None
        if success is not None:
            if success > now or not cursor["latest"]:
                raise ValueError("Invalid archive success")
            if tic in paged:
                inventory.current(db, tic)  # verifies the snapshot and product digests
            else:
                row = db.execute(
                    "SELECT records FROM inventory WHERE tic=? AND fingerprint=?",
                    (tic, cursor["latest"]),
                ).fetchone()
                if not row or identity(json.loads(row[0])) != cursor["latest"]:
                    raise ValueError("Invalid legacy snapshot")
        hosts.append(
            dict(
                tic=tic,
                source=table,
                last_success_utc=utc(success),
                snapshot_verified=success is not None,
                next_due_utc=utc(cursor["due"]) if cursor else None,
                due=not cursor or cursor["due"] <= now,
                consecutive_failures=cursor["failures"] if cursor else None,
                error=bool(cursor["error"]) if cursor else None,
            )
        )
    return limits, hosts


def snapshot(db, settings, directory):
    schedule = backup.schedule_status(settings)
    result = dict(
        reported_count=schedule["count"],
        cap=schedule["cap"],
        scheduled_success_utc=utc(schedule["success"]),
        consecutive_failures=schedule["failures"],
        latest_check="not requested",
    )
    if directory is None:
        return result
    parent = Path(directory).resolve(strict=True)
    if not parent.is_dir():
        raise ValueError("Use a snapshot directory")
    # Never follow a database-supplied path. Only inspect a child of the explicit root.
    for stamp, name in db.execute(
        "SELECT time,detail FROM events WHERE action='backup' ORDER BY id DESC"
    ):
        child = Path(name).name
        if re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}", child) and name == str(
            parent / child
        ):
            info, _ = inspect_snapshot(parent / child)
            return result | dict(latest_check="verified", logged_utc=utc(stamp), **info)
    return result | dict(latest_check="no matching log entry")


def report(root, backup_dir=None):
    with private_view(root) as store, store.db() as db:
        now = time.time()
        if store.verify(repair=False):
            raise ValueError("Damaged store")
        settings = dict(db.execute("SELECT key,value FROM settings"))
        slot = int(now // STEP)
        anchor = int(settings.get("monitor_start", slot))
        has_samples = bool(
            db.execute("SELECT 1 FROM observations_health LIMIT 1").fetchone()
        )
        if not 0 <= anchor <= slot or ("monitor_start" in settings) != has_samples:
            raise ValueError("Future or missing monitor start")
        first, closed = archives(db, anchor, slot)
        rolling, rows = trailing(db, first, now)
        budgets, hosts = campaigns_and_sync(db, rows, now)
        heartbeat = float(settings.get("heartbeat", 0))
        return dict(
            schema="exoseeker.stability.v1",
            as_of_utc=utc(now),
            target_slots=WIDTH,
            slot_seconds=STEP,
            first_fixed_start_utc=utc(first * STEP) if has_samples else None,
            next_fixed_end_utc=utc((anchor + WIDTH) * STEP) if has_samples else None,
            closure_pending=has_samples and slot >= anchor + WIDTH,
            archived=closed,
            trailing=rolling,
            active_limits=budgets,
            archive_cursors=hosts,
            backup=snapshot(db, settings, backup_dir),
            recent_heartbeat=bool(heartbeat and 0 <= now - heartbeat < STEP),
            remaining_review=[
                "Availability between samples and causes of interruptions",
                "Unattended operation and recovery after reboot or power loss",
                "Historical polling cadence and resource use between readings",
                "Independent storage and restore rehearsal",
            ],
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data"))
    parser.add_argument("--backup-dir", type=Path)
    args = parser.parse_args(argv)
    try:
        print(encode(report(args.root, args.backup_dir)))
        return 0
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
        print(encode(dict(error=type(exc).__name__)))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
