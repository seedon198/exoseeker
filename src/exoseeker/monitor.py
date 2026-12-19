"""Sample a running worker. Never count a missing interval as observed uptime."""

import time
from datetime import UTC, datetime

import psutil

from .store import encode

INTERVAL = 120
DAYS = 14
SPAN = 48 * 3600
AUDIT_PERIOD = 6 * 3600


def audit(store, now, *, force=False):
    with store.db() as db:
        last = db.execute("SELECT max(checked) FROM integrity_runs").fetchone()[0]
    if not force and last and 0 <= now - last < AUDIT_PERIOD:
        return
    problems = store.verify(repair=True)
    with store.db(True) as db:
        db.execute(
            "INSERT INTO integrity_runs(checked,bad,detail) VALUES(?,?,?)",
            (now, len(problems), encode(problems[:30])),
        )
        if problems:
            db.execute(
                "INSERT INTO events(time,action,detail) VALUES(?,?,?)",
                (now, "integrity alert", encode(problems[:10])),
            )
    return problems


def sample(store, instance, state, now):
    slot = int(now // INTERVAL)
    with store.db() as db:
        if db.execute(
            "SELECT 1 FROM observations_health WHERE slot=?", (slot,)
        ).fetchone():
            return
    net = psutil.net_io_counters()
    free = psutil.disk_usage(store.root).free
    rss = psutil.Process().memory_info().rss
    memory = psutil.virtual_memory().percent
    cpu = psutil.cpu_percent(interval=0.1)
    with store.db(True) as db:
        completed, errors, expired = db.execute(
            """SELECT
          count(*) FILTER (WHERE state='completed'),
          count(*) FILTER (WHERE state IN ('quarantined','failed','retry_pending')),
          count(*) FILTER (WHERE state='running' AND expires<=?) FROM jobs""",
            (now,),
        ).fetchone()
        db.execute(
            """INSERT OR IGNORE INTO observations_health
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                slot,
                now,
                instance,
                state,
                completed,
                errors,
                expired,
                rss,
                free,
                memory,
                cpu,
                net.bytes_recv if net else None,
                net.bytes_sent if net else None,
            ),
        )
        # Only disposable telemetry has an expiry. Never prune events, audits or science.
        db.execute(
            "DELETE FROM observations_health WHERE slot<=?",
            (slot - DAYS * 86400 // INTERVAL,),
        )


def summary(db, now=None):
    now = time.time() if now is None else now
    slot = int(now // INTERVAL)
    start = slot - SPAN // INTERVAL + 1
    aggregate = db.execute(
        """SELECT min(recorded), max(recorded), count(*),
             min(slot), count(DISTINCT instance), max(rss), min(free),
             max(memory), max(cpu), count(*) FILTER (WHERE failed>0 OR expired>0),
             count(*) FILTER (WHERE state!='available') FROM observations_health
             WHERE slot BETWEEN ? AND ?""",
        (start, slot),
    ).fetchone()
    first, last, count, first_slot, workers, rss, free, memory, cpu, issues, limited = (
        aggregate
    )
    # A worker may still report in the current, unfinished interval.
    expected = slot - first_slot + int(last >= slot * INTERVAL) if count else 0
    last_audit = db.execute(
        "SELECT checked,bad FROM integrity_runs ORDER BY id DESC LIMIT 1"
    ).fetchone()
    alerts = db.execute(
        "SELECT count(*) FROM integrity_runs WHERE bad>0 AND checked>=?", (now - SPAN,)
    ).fetchone()[0]
    hours = db.execute(
        """SELECT slot / ? AS hour,count(*) AS samples,
               max(memory) AS memory, max(cpu) AS cpu, max(rss) AS rss,
               max(failed+expired) AS issues FROM observations_health
               WHERE slot BETWEEN ? AND ? GROUP BY hour ORDER BY hour""",
        (3600 // INTERVAL, start, slot),
    ).fetchall()
    rates = None
    pair = db.execute(
        """SELECT recorded,received,sent FROM observations_health WHERE slot BETWEEN ? AND ?
                          ORDER BY slot""",
        (slot - 2, slot),
    ).fetchall()
    if len(pair) >= 2 and None not in (*pair[-1], *pair[-2]):
        then, rx, tx = pair[-2]
        end, rx1, tx1 = pair[-1]
        if (
            rx1 >= rx
            and tx1 >= tx
            and 0 < end - then < INTERVAL * 1.75
            and now - end < INTERVAL * 1.75
        ):
            rates = dict(
                receive_bps=round((rx1 - rx) / (end - then)),
                send_bps=round((tx1 - tx) / (end - then)),
            )
    return dict(
        first=first,
        last=last,
        as_of=datetime.fromtimestamp(now, UTC).isoformat(),
        interval_s=INTERVAL,
        window_s=SPAN,
        target_samples=SPAN // INTERVAL,
        samples=count,
        missing_since_first=expected - count,
        instances=workers,
        rss_peak=rss,
        free_min=free,
        memory_peak=memory,
        cpu_peak=cpu,
        issues=issues,
        limited=limited,
        network=rates,
        integrity=dict(last_audit) if last_audit else None,
        audit_alerts=alerts,
        hourly=[dict(r) for r in hours],
    )
