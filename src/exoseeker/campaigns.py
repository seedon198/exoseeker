"""Versioned, bounded validation campaigns. Only approved, pinned control inputs."""

import json
import os
import shutil
import time
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from . import budgets, inventory, pipeline, science
from .store import encode, identity, sha, sync_dir


class Cohort(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tic: int = Field(gt=0, lt=10**16)
    sectors: list[int] = Field(min_length=1, max_length=2)


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    mode: Literal["validation"]
    name: str = Field(pattern=r"^[a-z][a-z0-9-]{1,39}$")
    version: int = Field(ge=1, le=99999)
    objective: str = Field(min_length=12, max_length=500)
    method: Literal["spoc-bls-control-v1"]
    targets: list[Cohort] = Field(min_length=1, max_length=64)
    budget: dict[str, int]
    poll_hours: int = Field(ge=1, le=168)


def freeze(config):
    proposal = Proposal.model_validate(config)
    budgets.Budget.from_dict(proposal.budget)
    seen = set()
    targets = []
    for item in proposal.targets:
        if (
            item.tic in seen
            or item.sectors != sorted(set(item.sectors))
            or max(item.sectors) - min(item.sectors) > 1
        ):
            raise ValueError("Duplicate target or unsupported visit")
        seen.add(item.tic)
        products = [
            r
            for r in pipeline.RETURNS
            if r["tic"] == item.tic and r["sector"] in item.sectors
        ]
        products.sort(key=lambda r: r["sector"])
        if item.sectors != [p["sector"] for p in products]:
            raise ValueError("Target outside frozen return-visit controls")
        targets.append(
            item.model_dump()
            | dict(
                products=products,
                reference=pipeline.CONTROLS[str(item.tic)]["reference"],
            )
        )
    return proposal.model_dump() | dict(
        targets=targets, prep=science.PREP, grid=science.GRID, limits=science.CHECK
    )


def read_plan(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
        raise ValueError("Expected a bounded local plan file")

    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("Duplicate field in campaign plan")
        return dict(pairs)

    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def priority(target):
    # More consecutive sectors first, then favor smaller transfers within a stratum.
    return 10 * len(target["products"]) - (
        sum(p["bytes"] for p in target["products"]) // 1_000_000
    )


def _action(db, key, state, reason):
    if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500:
        raise ValueError("A reason is required")
    now = time.time()
    rev = db.execute(
        "INSERT INTO campaign_actions(campaign,state,reason,recorded) VALUES(?,?,?,?)",
        (key, state, reason.strip(), now),
    ).lastrowid
    db.execute(
        "INSERT INTO events(time,action,detail) VALUES(?,?,?)",
        (now, "campaign " + state, key),
    )
    return dict(id=key, state=state, revision=rev)


def register(store, config):
    plan = freeze(config)
    key = identity(plan)
    with store.db(True) as db:
        prior = db.execute(
            "SELECT id,state,revision FROM current_campaigns WHERE name=? AND version=?",
            (plan["name"], plan["version"]),
        ).fetchone()
        if prior:
            if prior["id"] != key:
                raise ValueError(
                    "Campaign version already frozen with different inputs"
                )
            return dict(prior)
        db.execute(
            "INSERT INTO campaigns VALUES(?,?,?,?,?)",
            (key, plan["name"], plan["version"], encode(plan), time.time()),
        )
        db.executemany(
            "INSERT INTO campaign_targets(campaign,tic,priority) VALUES(?,?,?)",
            [(key, t["tic"], priority(t)) for t in plan["targets"]],
        )
        return _action(db, key, "paused", "Registered validation plan")


def transition(store, key, action, reason, revision):
    with store.db(True) as db:
        row = db.execute(
            "SELECT state,revision FROM current_campaigns WHERE id=?", (key,)
        ).fetchone()
        if not row or row["revision"] != revision or type(revision) is not int:
            raise ValueError("Missing or stale campaign revision")
        states = {
            ("paused", "resume"): "active",
            ("active", "pause"): "paused",
            ("active", "retire"): "retired",
            ("paused", "retire"): "retired",
        }
        state = states.get((row["state"], action))
        if not state:
            raise ValueError("Invalid campaign transition")
        return _action(db, key, state, reason)


def seed(store, folder):
    """Reuse only verified FITS bytes, never trust or overwrite an existing object."""
    folder = Path(folder)
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Invalid control cache")
    count = 0
    for item in pipeline.RETURNS:
        src = folder / item["product"]
        dest = store.artifact(item["sha256"])
        if not src.exists():
            continue
        if (
            src.is_symlink()
            or not src.is_file()
            or src.stat().st_size != item["bytes"]
            or sha(src) != item["sha256"]
        ):
            raise ValueError("Damaged control cache")
        science.validate(src, item["tic"], item["sector"])
        if not dest.exists():
            if shutil.disk_usage(store.root).free < 2**30 + item["bytes"]:
                raise OSError("Disk reserve")
            with NamedTemporaryFile(dir=store.objects) as f:
                with src.open("rb") as r:
                    shutil.copyfileobj(r, f)
                f.flush()
                os.fsync(f.fileno())
                if sha(Path(f.name)) != item["sha256"]:
                    raise OSError("Copy verification failed")
                try:
                    os.link(f.name, dest)
                except FileExistsError:
                    pass
                sync_dir(store.objects)
        if dest.is_symlink() or sha(dest) != item["sha256"]:
            raise ValueError("Corrupted cached object")
        count += 1
    return count


def _plan(key, raw):
    plan = json.loads(raw)
    if identity(plan) != key or plan["mode"] != "validation":
        raise ValueError("Invalid campaign digest")
    return plan


def _target(plan, tic):
    return next(t for t in plan["targets"] if t["tic"] == tic)


def _available(products, current):
    for p in products:
        if not any(
            all(
                c[k] == p[k]
                for k in ("tic", "sector", "obsid", "release_mjd", "product")
            )
            for c in current
        ):
            return False
    return True


_GRAPH = """WITH RECURSIVE graph(id) AS (
    SELECT ? UNION SELECT job FROM run_diagnostics WHERE run=?
    UNION SELECT d.parent FROM dependencies d JOIN graph g ON g.id=d.child)"""


def _admit(store, key, tic):
    with store.db(True) as db:
        row = db.execute(
            """SELECT t.next_step,t.checked,c.plan FROM current_campaigns c JOIN campaign_targets t ON t.campaign=c.id
            WHERE c.state='active' AND c.id=? AND t.tic=?""",
            (key, tic),
        ).fetchone()
        if not row:
            return False
        plan = _plan(key, row["plan"])
        target = _target(plan, tic)
        step = row["next_step"]
        h = inventory.status(db, tic)
        if (
            not h["latest"]
            or not h["success"]
            or h["success"] + plan["poll_hours"] * 3600 <= time.time()
            or h["error"]
            or h["page"] != 1
            or h["due"] <= time.time()
        ):
            return False
        if row["checked"] == h["latest"]:
            return False
        products = target["products"][: step + 1]
        available = _available(products, inventory.current(db, tic))
        if not available or step >= len(target["products"]):
            detail = (
                "All pinned visits admitted"
                if available
                else "Missing or changed release · no substitution"
            )
            db.execute(
                "UPDATE campaign_targets SET checked=?,detail=? WHERE campaign=? AND tic=?",
                (h["latest"], detail, key, tic),
            )
            return False
        if (
            step
            and db.execute(
                """SELECT 1 FROM campaign_jobs cj JOIN jobs j ON j.id=cj.job
          JOIN campaign_runs r ON r.campaign=cj.campaign AND r.run=cj.run
          WHERE r.campaign=? AND r.tic=? AND j.state!='completed' LIMIT 1""",
                (key, tic),
            ).fetchone()
        ):
            return False
        # Fail closed when the packaged control design changes under an old plan.
        if (
            any(p not in pipeline.RETURNS for p in products)
            or plan["prep"] != science.PREP
            or plan["limits"] != science.CHECK
        ):
            raise ValueError("Control changed, register a new version")
        chosen = {p["product"]: p["sha256"] for p in products}
        run = pipeline.stage_graph(
            store, db, tic, chosen, target["reference"], None, plan["grid"]
        )
        now = time.time()
        db.execute(
            "INSERT INTO campaign_runs VALUES(?,?,?,?,?,?)",
            (key, tic, step, run, h["latest"], now),
        )
        db.execute(
            _GRAPH + " INSERT INTO campaign_jobs SELECT ?,?,id FROM graph",
            (run, run, key, run),
        )
        db.execute(
            "UPDATE campaign_targets SET last_turn=?,next_step=?,checked=NULL,detail=NULL WHERE campaign=? AND tic=?",
            (now, step + 1, key, tic),
        )
        db.execute(
            "INSERT INTO events(time,action,detail) VALUES(?,'visit admitted',?)",
            (now, encode(dict(tic=tic, campaign=key, run=run))),
        )
        return True


def job_budget(store, job):
    with store.db() as db:
        rows = db.execute(
            """SELECT DISTINCT c.id,c.plan,c.state FROM campaign_jobs cj JOIN current_campaigns c ON c.id=cj.campaign
          WHERE cj.job=?""",
            (job,),
        ).fetchall()
    if not rows:
        return None
    # An operator can pause the final owner between claiming a job and
    # starting its transfer. Retain the admission limits for in-flight work.
    active = [r for r in rows if r[2] == "active"]
    policies = [_plan(k, p)["budget"] for k, p, _ in active or rows]
    return budgets.Budget.from_dict(
        {
            k: (max if k == "reserve_mb" else min)(p[k] for p in policies)
            for k in policies[0]
        }
    )


def tick(store, network):
    """Issue at most one request or one admission. Oldest last turn wins after initial priority."""
    with store.db() as db:
        rows = db.execute("""SELECT c.id,c.plan,t.tic,t.checked,t.next_step FROM current_campaigns c JOIN campaign_targets t ON t.campaign=c.id
            WHERE c.state='active' ORDER BY t.last_turn IS NOT NULL,t.last_turn,t.priority DESC,c.created,t.tic""").fetchall()
    deferred = {}
    plans = {}
    for key, raw, tic, checked, step in rows:
        if key in plans:
            continue
        try:
            plan = _plan(key, raw)
            budget = budgets.Budget.from_dict(plan["budget"])
            plans[key] = (plan, budget)
            reason = budgets.pressure(store, budget, incoming_bytes=32 * budgets.MIB)
            if reason:
                deferred[key] = reason
        except (ValueError, KeyError, TypeError):
            deferred[key] = "invalid campaign definition"
        if store.setting("limit_" + key) != deferred.get(key, ""):
            store.set("limit_" + key, deferred.get(key, ""))
    for key, raw, tic, checked, step in rows:
        if key in deferred:
            continue
        plan, budget = plans[key]
        with store.db() as db:
            h = inventory.status(db, tic)
        if network and max(h["due"], h["expires"]) <= time.time():
            result = inventory.sync_page(
                store, tic, interval=plan["poll_hours"] * 3600, budget=budget
            )
            if result["action"] not in ("busy", "idle"):
                with store.db(True) as db:
                    db.execute(
                        "UPDATE campaign_targets SET last_turn=? WHERE campaign=? AND tic=?",
                        (time.time(), key, tic),
                    )
                return deferred, True
        if checked != h["latest"] and _admit(store, key, tic):
            return deferred, True
    return deferred, False


def invalid(db):
    problems = []
    for key, raw in db.execute("SELECT id,plan FROM campaigns"):
        try:
            plan = _plan(key, raw)
            actual = dict(
                db.execute(
                    "SELECT tic,priority FROM campaign_targets WHERE campaign=?", (key,)
                )
            )
            if actual != {t["tic"]: priority(t) for t in plan["targets"]}:
                raise ValueError("Invalid target set")
            if not db.execute(
                "SELECT 1 FROM current_campaigns WHERE id=?", (key,)
            ).fetchone():
                raise ValueError("Missing campaign history")
            seen = {tic: 0 for tic in actual}
            for tic, step, run, snapshot, manifest in db.execute(
                """SELECT r.tic,r.step,r.run,r.snapshot,m.manifest FROM campaign_runs r
                   JOIN runs m ON r.run=m.id WHERE r.campaign=? ORDER BY r.tic,r.step""",
                (key,),
            ):
                target = _target(plan, tic)
                if step != seen[tic] or step >= len(target["products"]):
                    raise ValueError("Unexpected visit sequence")
                seen[tic] += 1
                products = target["products"][: step + 1]
                record = json.loads(manifest)
                if (
                    record["reference"] != target["reference"]
                    or record["tic"] != tic
                    or {x["name"]: x["sha256"] for x in record["products"]}
                    != {x["product"]: x["sha256"] for x in products}
                    or not _available(products, inventory._snapshot(db, tic, snapshot))
                ):
                    raise ValueError("Changed visit")
                graph = {
                    x[0]
                    for x in db.execute(_GRAPH + " SELECT id FROM graph", (run, run))
                }
                edges = {
                    x[0]
                    for x in db.execute(
                        "SELECT job FROM campaign_jobs WHERE campaign=? AND run=?",
                        (key, run),
                    )
                }
                if edges != graph:
                    raise ValueError("Invalid campaign dependency graph")
            if seen != dict(
                db.execute(
                    "SELECT tic,next_step FROM campaign_targets WHERE campaign=?",
                    (key,),
                )
            ):
                raise ValueError("Invalid visit cursor")
        except (ValueError, TypeError, KeyError, StopIteration):
            problems.append("campaign " + key)
    return problems


def summary(db):
    out = []
    for row in db.execute("SELECT * FROM current_campaigns ORDER BY created DESC"):
        key = row["id"]
        plan = _plan(key, row["plan"])
        targets = []
        for entry in db.execute(
            "SELECT * FROM campaign_targets WHERE campaign=? ORDER BY priority DESC,tic",
            (key,),
        ):
            tic = entry["tic"]
            h = inventory.status(db, tic)
            t = _target(plan, tic)
            runs = [
                dict(x)
                for x in db.execute(
                    """SELECT cr.run,cr.step,cr.snapshot,cr.admitted,j.state,
                json_extract(m.comparison,'$.outcome') AS outcome FROM campaign_runs cr
                JOIN jobs j ON cr.run=j.id JOIN dependencies d ON d.child=j.id AND d.position=0
                LEFT JOIN results m ON m.job=d.parent WHERE cr.campaign=? AND cr.tic=? ORDER BY cr.step""",
                    (key, tic),
                )
            ]
            targets.append(
                dict(
                    tic=tic,
                    host=t["reference"]["name"],
                    sectors=t["sectors"],
                    priority=entry["priority"],
                    detail=entry["detail"],
                    archive=h,
                    available=len(inventory.current(db, tic)),
                    runs=runs,
                )
            )
        jobs = dict(
            db.execute(
                """SELECT state,count(DISTINCT j.id) FROM campaign_jobs cj JOIN jobs j ON j.id=cj.job
                  WHERE cj.campaign=? GROUP BY state""",
                (key,),
            )
        )
        seconds = db.execute(
            """SELECT sum(a.finished-a.started) FROM attempts a JOIN (SELECT DISTINCT job FROM campaign_jobs WHERE campaign=?) cj
             ON cj.job=a.job WHERE a.outcome='completed'""",
            (key,),
        ).fetchone()[0]
        history = [
            dict(r)
            for r in db.execute(
                "SELECT state,reason,recorded FROM campaign_actions WHERE campaign=? ORDER BY id DESC LIMIT 10",
                (key,),
            )
        ]
        reason = db.execute(
            "SELECT value FROM settings WHERE key=?", ("limit_" + key,)
        ).fetchone()
        out.append(
            dict(
                id=key,
                plan=plan,
                state=row["state"],
                revision=row["revision"],
                created=row["created"],
                targets=targets,
                jobs=jobs,
                history=history,
                stage_seconds=seconds,
                limited=reason[0] if reason else None,
            )
        )
    return out
