"""Loopback UI for persisted development runs. The worker never runs in the API."""

import hashlib
import json
import tempfile
import time
from pathlib import Path
from typing import Literal

import numpy as np
import psutil
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import (
    __version__,
    associations,
    campaigns,
    experiment,
    followup,
    monitor,
    validation,
)
from .backup import request_backup, schedule_status
from .store import encode, sha
from .supplement import checked_catalog

ASSETS = Path(__file__).parent
ACTIONS = Literal[
    "unreviewed", "shortlisted", "rejected", "ambiguous", "follow_up", "note"
]


class CampaignEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: int = Field(ge=1, strict=True)
    reason: str = Field(min_length=1, max_length=500)
    confirm: Literal["retire"] | None = None


class GroupEdit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    group: str = Field(min_length=5, max_length=100)
    revision: int = Field(ge=0, strict=True)
    reason: str = Field(min_length=1, max_length=1000)
    retire: str | None = Field(default=None, min_length=5, max_length=100)
    detections: list[str] = Field(default_factory=list, max_length=50)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    action: ACTIONS
    note: str = Field(default="", max_length=4000)

    @model_validator(mode="after")
    def require_note(self):
        if self.action in ("rejected", "note") and not self.note:
            raise ValueError("Document a reason or note")
        if "\x00" in self.note:
            raise ValueError("Invalid character")
        return self


def review_state(db, key):
    history = [
        dict(r)
        for r in db.execute(
            "SELECT id,action,note,created FROM reviews WHERE run=? ORDER BY id DESC",
            (key,),
        )
    ]
    current = next(
        (x["action"] for x in history if x["action"] != "note"), "unreviewed"
    )
    return dict(review=current, history=history)


def latest_checks(db, key):
    try:
        check, _ = checked_catalog(db, key)
        catalog = (check["summary"] | dict(checked=check["checked"])) if check else None
    except ValueError:
        catalog = dict(
            status="Catalog integrity failure",
            novelty="not established",
            checked=None,
            checks=[],
        )
    tls = db.execute(
        """SELECT e.payload,l.agreement,e.digest FROM evidence_links l
        JOIN analysis_evidence e USING(digest) WHERE l.run=? AND e.algorithm='TLS'
        ORDER BY e.imported DESC LIMIT 1""",
        (key,),
    ).fetchone()
    gaia = db.execute(
        """SELECT e.payload,e.digest FROM evidence_links l JOIN analysis_evidence e USING(digest)
        WHERE l.run=? AND e.algorithm='Gaia DR3' ORDER BY e.imported DESC LIMIT 1""",
        (key,),
    ).fetchone()
    fit = db.execute(
        """SELECT e.payload,e.digest FROM evidence_links l JOIN analysis_evidence e USING(digest)
        WHERE l.run=? AND e.algorithm='BATMAN' ORDER BY e.imported DESC LIMIT 1""",
        (key,),
    ).fetchone()
    pixel = db.execute(
        """SELECT e.payload,e.digest FROM evidence_links l JOIN analysis_evidence e USING(digest)
        WHERE l.run=? AND e.algorithm='aperture'
        ORDER BY CASE WHEN json_valid(CAST(e.payload AS TEXT)) THEN json_extract(CAST(e.payload AS TEXT),'$.tpf_sha256') IS NOT NULL ELSE 1 END DESC,e.imported DESC LIMIT 1""",
        (key,),
    ).fetchone()

    def verified(row):
        if row and hashlib.sha256(row["payload"]).hexdigest() == row["digest"]:
            return row

    tls, gaia, fit, pixel = map(verified, (tls, gaia, fit, pixel))
    summary = None
    if fit:
        data = json.loads(fit["payload"])
        summary = {k: data[k] for k in ("signal", "bootstrap", "limitations", "plot")}
        summary["bootstrap"].pop("draws", None)
        summary["digest"] = fit["digest"]
    return dict(
        fit=summary,
        aperture=json.loads(pixel["payload"]) | dict(digest=pixel["digest"])
        if pixel
        else None,
        gaia=json.loads(gaia["payload"]) if gaia else None,
        catalog=catalog,
        tls=(
            json.loads(tls["payload"])["signal"]
            | dict(
                agreement=tls["agreement"],
                digest=tls["digest"],
                warnings=json.loads(tls["payload"]).get("warnings", []),
            )
        )
        if tls
        else None,
    )


def checked_path(store, digest):
    path = store.artifact(digest)
    if not path.is_file() or sha(path) != digest:
        raise HTTPException(503, "Evidence unavailable or damaged")
    return path


def diagnostics(store, db, key):
    row = db.execute(
        """SELECT j.digest FROM run_diagnostics d JOIN jobs j ON j.id=d.job
                      WHERE d.run=? AND j.state='completed' ORDER BY j.created DESC LIMIT 1""",
        (key,),
    ).fetchone()
    if row:
        try:
            return json.loads(checked_path(store, row[0]).read_text())
        except (HTTPException, OSError, ValueError):
            return None


def status(store):
    with store.db() as db:
        db.execute("BEGIN")
        studies = validation.latest(db)
        catalog_pending = followup.catalog_pending(db)
        if associations.invalid_associations(db):
            groups = dict(
                groups=[],
                relations=[],
                history=[],
                revision=0,
                error="Signal integrity failure",
            )
        else:
            groups = associations.summary(db)
        health = monitor.summary(db)
        try:
            if campaigns.invalid(db):
                raise ValueError("Campaign history integrity failure")
            plans = campaigns.summary(db)
            campaign_error = None
        except (ValueError, KeyError, TypeError, StopIteration):
            plans = []
            campaign_error = "Campaign or archive integrity failure"
        archive_rows = {r["tic"]: dict(r) for r in db.execute("SELECT * FROM cursors")}
        for plan in plans:
            for target in plan["targets"]:
                entry = target["archive"]
                if plan["state"] == "active" or entry["tic"] not in archive_rows:
                    archive_rows[entry["tic"]] = entry
        cursors = [archive_rows[key] for key in sorted(archive_rows)]
        counts = dict(db.execute("SELECT state,count(*) FROM jobs GROUP BY state"))
        settings = dict(db.execute("SELECT key,value FROM settings"))
        calibration = experiment.progress(db, settings)
        active = [
            dict(r)
            for r in db.execute("""SELECT id,stage,tic,state,error,expires,updated FROM jobs
         WHERE state!='completed' ORDER BY state,created LIMIT 100""")
        ]
        stats = db.execute(
            """SELECT count(DISTINCT CASE WHEN stage='search' THEN tic END),
           sum(stage='preprocess'),max(updated),sum(updated>=?) FROM jobs WHERE state='completed'""",
            (time.time() - 3600,),
        ).fetchone()
        reports = []
        for row in db.execute("""SELECT r.id,r.created,m.comparison,j.state,r.manifest,j.tic,h.digest FROM runs r JOIN jobs j USING(id)
           JOIN dependencies d ON d.child=j.id AND d.position=0
           JOIN results m ON m.job=d.parent
           LEFT JOIN dependencies v ON v.child=j.id AND v.position=3
           LEFT JOIN jobs h ON h.id=v.parent AND h.state='completed' ORDER BY r.created DESC"""):
            host = {}
            if row["digest"]:
                try:
                    host = json.loads(checked_path(store, row["digest"]).read_text())
                except (HTTPException, OSError, ValueError):
                    pass
            reports.append(
                dict(
                    id=row["id"],
                    created=row["created"],
                    tic=row["tic"],
                    host=host,
                    diagnostics=diagnostics(store, db, row["id"]),
                    sensitivity=followup.summary(store, db, row["id"]),
                    sectors=[
                        p["sector"] for p in json.loads(row["manifest"])["products"]
                    ],
                    state=row["state"],
                    **json.loads(row["comparison"]),
                    **review_state(db, row["id"]),
                    **latest_checks(db, row["id"]),
                )
            )
        events = [
            dict(r)
            for r in db.execute("SELECT * FROM events ORDER BY id DESC LIMIT 10")
        ]
    age = time.time() - float(settings.get("heartbeat", 0))
    worker = settings.get("status", "unknown")
    if age >= 120 and worker != "stopped":
        worker = "no recent heartbeat"
    disk = psutil.disk_usage(store.root)
    return dict(
        version=__version__,
        mode="development controls",
        ai_requests=0,
        worker=worker,
        workers=int(age < 120 and worker not in ("stopped", "unknown")),
        paused=settings.get("pause") == "1",
        jobs=counts,
        stars=stats[0],
        observations=stats[1] or 0,
        last_checkpoint=stats[2],
        completed_last_hour=stats[3] or 0,
        last_sync=max((c["success"] for c in cursors if c["success"]), default=None),
        last_backup=float(settings["last_backup"])
        if settings.get("last_backup")
        else None,
        active=active,
        memory_percent=psutil.virtual_memory().percent,
        cpu_percent=psutil.cpu_percent(interval=0.1),
        disk_percent=disk.percent,
        disk_free_gib=round(disk.free / 2**30, 1),
        reports=reports,
        signals=groups,
        studies=studies,
        campaigns=plans,
        catalog_pending=catalog_pending,
        campaign_error=campaign_error,
        calibration=calibration,
        monitoring=health,
        backups=schedule_status(settings),
        archive=cursors,
        events=events,
    )


def plot_data(store, key):
    with store.db() as db:
        rows = db.execute(
            """SELECT d.position,p.digest FROM runs r JOIN dependencies d ON d.child=r.id
             JOIN jobs p ON p.id=d.parent WHERE r.id=? AND d.position IN (1,2)
             AND p.state='completed' ORDER BY d.position""",
            (key,),
        ).fetchall()
    if len(rows) != 2:
        raise HTTPException(404, "No complete curve and search for this run")
    with np.load(checked_path(store, rows[0]["digest"]), allow_pickle=False) as curve:
        data = {k: curve[k].tolist() for k in ("t", "flux", "y", "sector")}
    with np.load(checked_path(store, rows[1]["digest"]), allow_pickle=False) as peak:
        power, period = peak["power"], peak["period"]
        # Retain the highest power in each consecutive block, including the global peak.
        width = max(1, (len(power) + 3999) // 4000)
        idx = np.array(
            [i + np.argmax(power[i : i + width]) for i in range(0, len(power), width)]
        )
        data.update(period=period[idx].tolist(), power=power[idx].tolist())
    return data


def create_app(store):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=1)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    app.mount("/static", StaticFiles(directory=ASSETS / "static"), name="static")

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.method == "POST":
            headers = request.headers
            if (
                headers.get("x-exoseeker") != "review"
                or headers.get("origin") != "http://" + headers.get("host", "")
                or headers.get("sec-fetch-site", "same-origin") != "same-origin"
            ):
                return HTMLResponse("Same-origin request required", status_code=403)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'"
        )
        return response

    @app.get("/", response_class=HTMLResponse)
    def home():
        return (ASSETS / "index.html").read_text()

    @app.get("/api/status")
    def view():
        return status(store)

    @app.get("/api/runs/{key}/plot")
    def plot(key: str):
        return Response(
            json.dumps(plot_data(store, key), separators=(",", ":"), allow_nan=False),
            media_type="application/json",
        )

    @app.post("/api/runs/{key}/request/{check}")
    def check_request(key: str, check: Literal["sensitivity", "catalog"]):
        try:
            return followup.request(store, key, check)
        except (ValueError, KeyError, OSError) as exc:
            raise HTTPException(
                409, "Check requires a completed report and available inputs"
            ) from exc

    @app.post("/api/runs/{key}/review")
    def review(key: str, body: Review):
        with store.db(True) as db:
            if not db.execute(
                "SELECT 1 FROM runs JOIN jobs USING(id) WHERE id=? AND state='completed'",
                (key,),
            ).fetchone():
                raise HTTPException(404, "Run is not complete")
            db.execute(
                "INSERT INTO reviews(run,action,note,created) VALUES(?,?,?,?)",
                (key, body.action, body.note, time.time()),
            )
            return review_state(db, key)

    @app.post("/api/groups/{action}")
    def group(action: Literal["split", "merge"], body: GroupEdit):
        if (action == "split" and (body.retire is not None or not body.detections)) or (
            action == "merge" and (not body.retire or body.detections)
        ):
            raise HTTPException(
                422, "Choose either a subset to split or one group to merge"
            )
        with store.db() as db:
            if associations.invalid_associations(db):
                raise HTTPException(409, "Check signal integrity before editing")
        fn = associations.split if action == "split" else associations.merge
        try:
            key = fn(
                store,
                body.group,
                body.detections if action == "split" else body.retire,
                body.reason,
                revision=body.revision,
            )
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return dict(group=key)

    @app.post("/api/campaigns/{key}/{action}")
    def change_campaign(
        key: str, action: Literal["pause", "resume", "retire"], body: CampaignEdit
    ):
        if action == "retire" and body.confirm != "retire":
            raise HTTPException(422, "Retirement requires confirmation")
        try:
            return campaigns.transition(store, key, action, body.reason, body.revision)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/api/jobs/{key}/retry")
    def retry_job(key: str):
        with store.db() as db:
            if not db.execute(
                "SELECT 1 FROM jobs WHERE id=? AND state IN ('failed','quarantined')",
                (key,),
            ).fetchone():
                raise HTTPException(409, "No failed job to retry")
        try:
            store.retry(key)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return dict(queued=key)

    @app.post("/api/calibration/{action}")
    def calibration_control(action: Literal["pause", "resume"]):
        store.set("study_pause", "1" if action == "pause" else "0")
        store.event("calibration " + action, "dashboard")
        return dict(paused=action == "pause")

    @app.post("/api/worker/{action}")
    def control(action: Literal["pause", "resume"]):
        with store.db(True) as db:
            db.execute(
                "INSERT OR REPLACE INTO settings VALUES('pause',?)",
                ("1" if action == "pause" else "0",),
            )
            db.execute(
                "INSERT INTO events(time,action,detail) VALUES(?,?,'dashboard')",
                (time.time(), action),
            )
        return dict(paused=action == "pause")

    @app.post("/api/backup")
    def schedule_backup():
        try:
            return request_backup(store)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.get("/studies/calibration/{recipe}/final.json")
    def results(recipe: str):
        from .calibration_store import final_result

        try:
            with store.db() as db:
                report = final_result(db, recipe)
        except KeyError as exc:
            raise HTTPException(404, "No completed study for this recipe") from exc
        except (ValueError, TypeError, OSError) as exc:
            raise HTTPException(503, "Calibration report failed verification") from exc
        return Response(
            encode(report),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="calibration-{recipe[:12]}.json"'
            },
        )

    @app.get("/studies/{key}/plot.png")
    def control_plot(key: str):
        try:
            return Response(validation.study_plot(store, key), media_type="image/png")
        except KeyError as exc:
            raise HTTPException(404) from exc
        except (OSError, ValueError) as exc:
            raise HTTPException(503, "Control figure failed verification") from exc

    @app.get("/studies/{key}")
    def study(key: str):
        import re

        if not re.fullmatch("[a-f0-9]{64}", key):
            raise HTTPException(404)

        def chunks():
            with stream:
                while block := stream.read(65536):
                    yield block

        stream = tempfile.SpooledTemporaryFile(max_size=2**20)
        try:
            validation.write_zip(store, key, stream)
            stream.seek(0)
            return StreamingResponse(
                chunks(),
                media_type="application/zip",
                headers={
                    "Content-Disposition": f'attachment; filename="validation-{key[:12]}.zip"'
                },
            )
        except KeyError as exc:
            stream.close()
            raise HTTPException(404) from exc
        except (ValueError, OSError) as exc:
            stream.close()
            raise HTTPException(503, "Study integrity failure") from exc

    @app.get("/reports/{key}")
    def report(key: str):
        from .supplement import package

        try:
            return Response(
                package(store, key),
                media_type="application/zip",
                headers={
                    "Content-Disposition": f'attachment; filename="control-{key[:12]}.zip"'
                },
            )
        except KeyError as exc:
            raise HTTPException(404) from exc
        except (OSError, ValueError) as exc:
            raise HTTPException(503, "Report integrity failure") from exc

    return app
