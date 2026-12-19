"""Group detections on pinned TESS controls. Groups never imply a planet or novelty."""

import hashlib
import json
import math
import sqlite3
import time
import zipfile
from collections import defaultdict

import numpy as np

from .store import encode, identity, sha
from .supplement import checked_catalog

RULE = "control-overlap-v1"
PERIOD_TOLERANCE = 0.002
HARMONICS = (4 / 3, 3 / 2, 2, 3, 4)


def compare(a, b):
    """Compare ephemerides at sampled windows. All distances below are in days."""
    if a["tic"] != b["tic"]:
        raise ValueError("Cannot compare different TICs")
    ratio = max(a["period_d"], b["period_d"]) / min(a["period_d"], b["period_d"])
    limit = min(a["duration_h"], b["duration_h"]) / 48
    # One-to-one alignment in chronological order. In particular a harmonic
    # cannot count the same long-period event multiple times.
    i = shared = 0
    for t in a["centers"]:
        while i < len(b["centers"]) and b["centers"][i] < t - limit:
            i += 1
        if i < len(b["centers"]) and abs(b["centers"][i] - t) <= limit:
            shared += 1
            i += 1
    drift = max(
        (
            abs(
                math.remainder(
                    t - (target["epoch_bjd_tdb"] - 2457000), target["period_d"]
                )
            )
            for source, target in ((a, b), (b, a))
            for t in source["centers"]
        ),
        default=None,
    )
    detail = dict(
        rule=RULE,
        period_ratio=ratio,
        shared=shared,
        tolerance_d=limit,
        max_offset_d=drift,
    )
    if ratio - 1 <= PERIOD_TOLERANCE:
        if shared < 3 or drift is None or drift > limit:
            return "uncertain timing", detail
        if any(
            max(a[k], b[k]) > 2 * min(a[k], b[k])
            for k in ("duration_h", "depth_percent")
        ):
            return "inconsistent shape", detail
        return "consistent", detail
    if any(abs(ratio / x - 1) <= PERIOD_TOLERANCE for x in HARMONICS):
        return "possible harmonic", detail
    if shared >= 3:
        return "partial overlap", detail
    return "different", detail


def _pending(db):
    # Rechecking a reference can create another report of an existing signal.
    # Query only unseen report/source pairs. The full provenance stays in runs.
    return db.execute("""
        WITH sources(run,algorithm,source,payload) AS (
            SELECT d.child,'BLS',j.digest,m.comparison
            FROM dependencies d JOIN jobs j ON j.id=d.parent
            JOIN results m ON m.job=d.parent
            WHERE d.position=0 AND j.state='completed' AND j.stage='compare'
            UNION ALL
            SELECT l.run,e.algorithm,e.digest,e.payload
            FROM evidence_links l JOIN analysis_evidence e ON e.digest=l.digest
            WHERE e.algorithm='TLS'
        )
        SELECT s.*, r.manifest, j.tic, c.digest AS curve FROM sources s
        JOIN runs r ON r.id=s.run JOIN jobs j ON j.id=r.id
        JOIN dependencies d ON d.child=r.id AND d.position=1
        JOIN jobs c ON c.id=d.parent AND c.stage='combine'
        WHERE j.state='completed' AND c.state='completed' AND NOT EXISTS (
            SELECT 1 FROM signal_origins o WHERE o.run=s.run AND o.source=s.source)
        ORDER BY r.created,r.id,s.algorithm,s.source""").fetchall()


def _extract(store, row):
    """Use only verified, pinned development curves. Ignore catalog labels."""
    from .pipeline import CONTROLS, pins

    raw = row["payload"]
    if (
        hashlib.sha256(raw.encode() if isinstance(raw, str) else raw).hexdigest()
        != row["source"]
    ):
        raise ValueError("Detection source checksum mismatch")
    manifest = json.loads(row["manifest"])
    pinned = pins(row["tic"]) if str(row["tic"]) in CONTROLS else {}
    if (
        manifest["sample"] != "development"
        or manifest["tic"] != row["tic"]
        or not manifest["products"]
        or any(
            p["name"] not in pinned
            or p["sha256"] != pinned[p["name"]]
            or p["sector"] != int(p["name"].split("-")[1][1:])
            for p in manifest["products"]
        )
    ):
        raise ValueError("Expected pinned TESS development inputs")
    data = json.loads(raw)
    if data["sample"] != "development control":
        raise ValueError("Only development controls may be indexed")
    fields = ("period_d", "epoch_bjd_tdb", "duration_h", "depth_percent")
    src = data["signal"]
    params = {k: src[k] for k in fields}
    if (
        not all(math.isfinite(x) and x > 0 for x in params.values())
        or params["duration_h"] >= params["period_d"] * 24
    ):
        raise ValueError("Invalid detection parameters")
    if row["algorithm"] == "TLS" and (
        data["run_id"] != row["run"]
        or data["tic"] != row["tic"]
        or data["schema"] != "exoseeker.tls.v1"
        or data["provenance"]["curve_sha256"] != row["curve"]
    ):
        raise ValueError("Invalid TLS provenance")

    path = store.artifact(row["curve"])
    if sha(path) != row["curve"]:
        raise ValueError("Combined curve checksum mismatch")
    with np.load(path, allow_pickle=False) as curve:
        t = curve["t"]
        sectors = sorted(map(int, np.unique(curve["sector"])))
    if sectors != sorted(p["sector"] for p in manifest["products"]):
        raise ValueError("Signal sector coverage changed")
    # The TLS attachment stores only a count. Recover actual sampled midpoints
    # without rerunning either search or filling gaps.
    dt = t - (src["epoch_bjd_tdb"] - 2457000)
    n = np.rint(dt / src["period_d"])
    in_box = np.abs(dt - n * src["period_d"]) < src["duration_h"] / 48
    cycles, counts = np.unique(n[in_box], return_counts=True)
    centers = (
        src["epoch_bjd_tdb"] - 2457000 + cycles[counts >= 3] * src["period_d"]
    ).tolist()
    events = src["sampled_events"]
    if isinstance(events, list):
        events = len(events)
    if type(events) is not int or len(centers) != events:
        raise ValueError("Sampled event count differs from evidence")
    flags = src.get("flags", []) if row["algorithm"] == "BLS" else []
    if not isinstance(flags, list) or not all(isinstance(flag, str) for flag in flags):
        raise ValueError("Invalid detection flags")
    return dict(
        **params,
        tic=row["tic"],
        algorithm=row["algorithm"],
        curve=row["curve"],
        sectors=sectors,
        events=events,
        centers=centers,
        flags=flags,
    )


def _move(db, action, src, dst, detections, reason):
    if (
        not isinstance(reason, str)
        or not 1 <= len(reason.strip()) <= 2000
        or "\x00" in reason
    ):
        raise ValueError("Document a reason in 1–2000 characters")
    seq = db.execute(
        """INSERT INTO signal_actions(action,src,dst,reason,rule,created)
                      VALUES(?,?,?,?,?,?)""",
        (action, src, dst, reason.strip(), RULE, time.time()),
    ).lastrowid
    db.executemany(
        "INSERT INTO signal_membership VALUES(?,?)",
        [(seq, key) for key in sorted(detections)],
    )


def _group_id(seed):
    return "SIG-" + identity(seed)[:20].upper()


def _associate(db, detection, record):
    """Never merge existing groups or use an ambiguous bridge as an identity."""
    tic = record["tic"]
    db.execute(
        "INSERT INTO signal_detections VALUES(?,?,?,?,?)",
        (detection, tic, record["algorithm"], record["curve"], encode(record)),
    )
    matches = defaultdict(list)
    for key, group, raw in db.execute(
        """
            SELECT d.id,g.group_id,d.record FROM signal_detections d
            JOIN signal_current g ON g.detection=d.id WHERE d.tic=?""",
        (tic,),
    ):
        kind, detail = compare(record, json.loads(raw))
        first, second = sorted([key, detection])
        db.execute(
            "INSERT INTO signal_pairs VALUES(?,?,?,?)",
            (first, second, kind, encode(detail)),
        )
        matches[group].append(kind == "consistent")
    choices = [g for g, agreement in matches.items() if any(agreement)]
    if len(choices) == 1 and all(matches[choices[0]]):
        _move(
            db,
            "associate",
            None,
            choices[0],
            [detection],
            "All members match in one group",
        )
    else:
        target = _group_id(detection)
        db.execute("INSERT INTO signal_groups VALUES(?,?)", (target, tic))
        reason = (
            "Ambiguous group membership" if choices else "No unique matching ephemeris"
        )
        _move(db, "seed", None, target, [detection], reason)


def _index(store, row):
    record = _extract(store, row)
    detection = identity(record)
    with store.db(True) as db:
        known = db.execute(
            "SELECT 1 FROM signal_detections WHERE id=?", (detection,)
        ).fetchone()
        if not known:
            _associate(db, detection, record)
        linked = db.execute(
            """INSERT INTO signal_origins VALUES(?,?,?) ON CONFLICT(run,source) DO NOTHING""",
            (row["run"], row["source"], detection),
        ).rowcount
    return int(not known), linked


def sync(store):
    """Commit each valid source independently and report failures after draining."""
    with store.db() as db:
        pending = _pending(db)
    added = linked = 0
    errors = []
    for row in pending:
        try:
            new, origin = _index(store, row)
            added += new
            linked += origin
        except (
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            ArithmeticError,
            OSError,
            EOFError,
            zipfile.BadZipFile,
            sqlite3.IntegrityError,
        ) as exc:
            errors.append(f"{row['source'][:16]} {type(exc).__name__}")
    if errors:
        raise ValueError(
            f"{len(errors)} source(s) failed association. " + ", ".join(errors)
        )
    with store.db() as db:
        groups, detections = db.execute(
            "SELECT count(DISTINCT group_id), count(*) FROM signal_current"
        ).fetchone()
    return dict(added=added, linked=linked, groups=groups, detections=detections)


def _version(db):
    return db.execute("SELECT coalesce(max(id),0) FROM signal_actions").fetchone()[0]


def _active(db, group, revision):
    if revision is not None and _version(db) != revision:
        raise ValueError("Stale revision. Refresh groups before editing")
    rows = db.execute(
        """SELECT g.tic,c.detection FROM signal_current c
          JOIN signal_groups g ON g.id=c.group_id WHERE c.group_id=?""",
        (group,),
    ).fetchall()
    if not rows:
        raise ValueError("Unknown or inactive signal group")
    return rows[0][0], {r[1] for r in rows}


def merge(store, keep, retire, reason, *, revision=None):
    """Move every detection from retire to keep, preserving both identifiers."""
    with store.db(True) as db:
        host, _ = _active(db, keep, revision)
        source, members = _active(db, retire, revision)
        if host != source or keep == retire:
            raise ValueError("Select two different active groups on the same TIC")
        _move(db, "merge", retire, keep, members, reason)
    return keep


def split(store, group, detections, reason, *, revision=None):
    """Separate a proper subset. Undoing an exact merge reactivates its prior ID."""
    with store.db(True) as db:
        host, members = _active(db, group, revision)
        if (
            not isinstance(detections, (list, tuple, set))
            or not all(isinstance(v, str) for v in detections)
            or len(set(detections)) != len(detections)
            or not detections
            or not set(detections) < members
        ):
            raise ValueError("Select a nonempty proper subset of current detections")
        for seq, source in db.execute(
            """SELECT a.id,a.src FROM signal_actions a
                WHERE a.action='merge' AND a.dst=? AND NOT EXISTS
                (SELECT 1 FROM signal_current c WHERE c.group_id=a.src)
                ORDER BY a.id DESC""",
            (group,),
        ):
            old = {
                r[0]
                for r in db.execute(
                    "SELECT detection FROM signal_membership WHERE action=?", (seq,)
                )
            }
            if old == set(detections):
                target = source
                break
        else:
            target = _group_id([group, sorted(detections), _version(db)])
            db.execute("INSERT INTO signal_groups VALUES(?,?)", (target, host))
        _move(db, "split", group, target, detections, reason)
    return target


def _priority(group, catalogs, conflicts):
    """Order a control-review queue by reasons to inspect, never by planet odds."""
    high = set(conflicts)
    medium = set()
    for d in group["detections"]:
        medium.update(d["flags"])
        if d["events"] < 3:
            medium.add("Fewer than three sampled windows")
        if d["algorithm"] == "BLS":
            for run in d["runs"]:
                status = catalogs.get(run)
                if status and (
                    "alias" in status.lower() or status == "Conflicting catalog labels"
                ):
                    high.add(status)
                elif status in (
                    None,
                    "Incomplete verification",
                    "No conclusive overlap",
                ):
                    medium.add("Missing or incomplete catalog assessment")
    if len(group["algorithms"]) == 1:
        medium.add("One detection algorithm in this group")
    reasons = sorted(high) + sorted(medium)
    return dict(
        priority="high" if high else "medium" if medium else "routine",
        reasons=reasons or ["No priority flags under the control review rules"],
    )


def _summary(db):
    actions = {
        r["id"]: dict(r, detections=[])
        for r in db.execute("SELECT * FROM signal_actions ORDER BY id")
    }
    for seq, detection in db.execute(
        "SELECT action,detection FROM signal_membership ORDER BY action,detection"
    ):
        actions[seq]["detections"].append(detection)
    manual = {
        event[key]
        for event in actions.values()
        if event["src"]
        for key in ("src", "dst")
    }
    origins = defaultdict(list)
    catalogs = {}
    for detection, run in db.execute(
        "SELECT DISTINCT detection,run FROM signal_origins ORDER BY detection,run"
    ):
        origins[detection].append(run)
        if run not in catalogs:
            try:
                recent, _ = checked_catalog(db, run)
                catalogs[run] = recent["summary"]["status"] if recent else None
            except (KeyError, ValueError):
                catalogs[run] = None
    groups = {}
    owners = {}
    rows = db.execute("""SELECT d.id,c.group_id,d.record FROM signal_detections d
        JOIN signal_current c ON c.detection=d.id ORDER BY d.algorithm,d.id""")
    for key, group, raw in rows:
        record = json.loads(raw)
        if identity(record) != key or not origins[key]:
            raise ValueError("Invalid detection record")
        owners[key] = group
        g = groups.setdefault(
            group,
            dict(id=group, tic=record["tic"], detections=[], manual=group in manual),
        )
        record.pop("centers")
        g["detections"].append(dict(record, id=key, runs=origins[key]))

    relations = []
    conflicts = defaultdict(set)
    for a, b, kind, detail in db.execute(
        "SELECT * FROM signal_pairs ORDER BY first,second"
    ):
        left, right = owners[a], owners[b]
        if left == right:
            if kind != "consistent":
                conflicts[left].add("Manual grouping includes discordant detections")
            continue
        if kind == "different":
            continue
        label = "consistent but separate" if kind == "consistent" else kind
        for group in [left, right]:
            conflicts[group].add("Cross-group comparison · " + label)
        relations.append(
            dict(
                left=left,
                right=right,
                kind=label,
                detail=dict(json.loads(detail), first=a, second=b),
            )
        )

    for g in groups.values():
        for key in ("sectors", "runs"):
            g[key] = sorted({value for d in g["detections"] for value in d[key]})
        g["algorithms"] = sorted({d["algorithm"] for d in g["detections"]})
        g.update(_priority(g, catalogs, conflicts[g["id"]]))
    queue = sorted(groups.values(), key=lambda g: (g["priority"], g["tic"], g["id"]))
    return dict(
        groups=queue,
        relations=relations,
        history=list(actions.values()),
        revision=max(actions, default=0),
    )


def summary(db):
    """Read a consistent snapshot, including private reasons, without writing."""
    if db.in_transaction:
        return _summary(db)
    db.execute("BEGIN")
    try:
        return _summary(db)
    finally:
        db.rollback()


def invalid_associations(db):
    """Audit derivations and references. Works on raw SQLite backup connections too."""
    if db.execute("PRAGMA user_version").fetchone()[0] < 6:
        return []
    active = db.in_transaction
    if not active:
        db.execute("BEGIN")
    try:
        return _audit(db)
    except (ValueError, TypeError, KeyError, ArithmeticError):
        return ["malformed signal association"]
    finally:
        if not active:
            db.rollback()


def _audit(db):
    records = {}
    counts = defaultdict(int)
    for key, tic, algorithm, curve, raw in db.execute(
        "SELECT id,tic,algorithm,curve,record FROM signal_detections"
    ):
        record = json.loads(raw)
        if identity(record) != key or (tic, algorithm, curve) != (
            record["tic"],
            record["algorithm"],
            record["curve"],
        ):
            return ["detection " + key]
        records[key] = record
        counts[tic] += 1

    valid = set()
    sources = db.execute("""
        SELECT o.detection,o.source,j.tic,c.digest,m.comparison,e.payload
        FROM signal_origins o JOIN jobs j ON j.id=o.run
        LEFT JOIN dependencies d ON d.child=j.id AND d.position=1
        LEFT JOIN jobs c ON c.id=d.parent
        LEFT JOIN dependencies p ON p.child=j.id AND p.position=0
        LEFT JOIN results m ON m.job=p.parent
        LEFT JOIN evidence_links l ON l.run=o.run AND l.digest=o.source
        LEFT JOIN analysis_evidence e ON e.digest=l.digest AND e.algorithm='TLS'""")
    for key, source, tic, curve, bls, tls in sources:
        record = records[key]
        raw = bls.encode() if record["algorithm"] == "BLS" and bls else tls
        if (
            record["tic"] != tic
            or record["curve"] != curve
            or not raw
            or hashlib.sha256(raw).hexdigest() != source
        ):
            return ["signal origin " + key]
        valid.add(key)
    if valid != records.keys():
        return ["missing signal origin"]

    pairs = 0
    for first, second, kind, detail in db.execute("SELECT * FROM signal_pairs"):
        if compare(records[first], records[second]) != (kind, json.loads(detail)):
            return ["signal pair " + first + " " + second]
        pairs += 1
    if pairs != sum(n * (n - 1) // 2 for n in counts.values()):
        return ["missing signal pair"]

    current = {}
    for key, src, dst, tic in db.execute("""
        SELECT m.detection,a.src,a.dst,g.tic FROM signal_actions a
        JOIN signal_groups g ON g.id=a.dst
        LEFT JOIN signal_membership m ON m.action=a.id ORDER BY a.id"""):
        if not key or current.get(key) != src or records[key]["tic"] != tic:
            return ["inconsistent signal action"]
        current[key] = dst
    return [] if current.keys() == records.keys() else ["missing signal membership"]
