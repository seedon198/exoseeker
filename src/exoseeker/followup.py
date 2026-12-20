"""Researcher-requested control checks. Never create a detection or edit a run."""

import json
import time
from pathlib import Path

from . import science, sensitivity
from .store import encode, identity, sha


def recipe(manifest):
    return {
        "manifest": manifest,
        "schema": sensitivity.SCHEMA,
        "method_sha256": sha(Path(sensitivity.__file__)),
        "science_sha256": sha(Path(science.__file__)),
    }


def catalog_pending(db):
    when = db.execute(
        "SELECT value FROM settings WHERE key='catalog_request'"
    ).fetchone()
    if not when:
        return False
    checked = db.execute("SELECT max(checked) FROM catalog_checks").fetchone()[0]
    return (checked or 0) < float(when[0])


def request(store, run, check):
    with store.db(True) as db:
        row = db.execute(
            """SELECT j.tic,r.manifest FROM runs r JOIN jobs j ON j.id=r.id
                WHERE r.id=? AND j.stage='report' AND j.state='completed'""",
            (run,),
        ).fetchone()
        if not row:
            raise ValueError("A completed control report is required")
        now = time.time()
        if check == "catalog":
            if not catalog_pending(db):
                db.execute(
                    "INSERT OR REPLACE INTO settings VALUES('catalog_request',?)",
                    (str(now),),
                )
                db.execute(
                    "INSERT INTO events(time,action,detail) VALUES(?,'catalog refresh requested',?)",
                    (now, run),
                )
            return dict(pending=True)
        if check != "sensitivity":
            raise ValueError("Unknown follow-up")
        manifest = json.loads(row["manifest"])
        # Publication pins the original report as parent 0. Reuse only its
        # own validated raw inputs, in the manifest order.
        parents = db.execute(
            """SELECT j.id,j.digest FROM dependencies d JOIN dependencies v
            ON v.child=d.parent AND v.position=0 JOIN jobs j ON j.id=v.parent
            WHERE d.child=? AND d.position>=3 AND j.stage='download'
            AND j.state='completed' AND j.tic=? ORDER BY d.position""",
            (run, row["tic"]),
        ).fetchall()
        if not parents or [p["digest"] for p in parents] != [
            p["sha256"] for p in manifest["products"]
        ]:
            raise ValueError("Control inputs unavailable")
        before = db.total_changes
        key = store.enqueue(
            db,
            row["tic"],
            "sensitivity",
            recipe(manifest),
            [run, *[p["id"] for p in parents]],
        )
        if db.total_changes != before:
            db.execute(
                "INSERT INTO events(time,action,detail) VALUES(?,'detrending requested',?)",
                (now, key),
            )
        state = db.execute("SELECT state FROM jobs WHERE id=?", (key,)).fetchone()[0]
        return dict(job=key, state=state)


def records(store, db, run):
    for key, digest, state, raw in db.execute(
        """SELECT j.id,j.digest,j.state,j.spec
            FROM dependencies d JOIN jobs j ON d.child=j.id WHERE d.parent=? AND d.position=0
            AND j.stage='sensitivity' ORDER BY j.created DESC""",
        (run,),
    ):
        spec = json.loads(raw)
        if identity(spec) != key or spec["parents"][0] != run:
            raise ValueError("Invalid follow-up dependency")
        report = None
        if state == "completed":
            path = store.artifact(digest)
            if (
                path.is_symlink()
                or not path.is_file()
                or not 0 < path.stat().st_size <= 512000
                or sha(path) != digest
            ):
                raise ValueError("Damaged sensitivity output")
            report = json.loads(path.read_bytes())
            if (
                report["schema"] != spec["config"]["schema"]
                or report["provenance"]["tic"] != spec["tic"]
            ):
                raise ValueError("Mismatched sensitivity output")
        yield dict(job=key, state=state, sha256=digest, report=report)


def summary(store, db, run):
    try:
        return next(records(store, db, run), None)
    except (ValueError, OSError, KeyError, IndexError, TypeError):
        return dict(state="integrity failure", job=None, sha256=None, report=None)


def run_check(config, paths):
    if config != recipe(config["manifest"]):
        raise ValueError("Sensitivity method changed. Request a new check.")
    result = sensitivity.analyze(config["manifest"], paths[1:])
    return encode(result)
