"""Loopback-only, read-only development observatory."""

import json
import time
from pathlib import Path

import psutil
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .store import sha


def status(store):
    with store.db() as db:
        cursors = [dict(r) for r in db.execute("SELECT * FROM cursors")]
        counts = dict(db.execute("SELECT state,count(*) FROM jobs GROUP BY state"))
        settings = dict(db.execute("SELECT key,value FROM settings"))
        active = [
            dict(r)
            for r in db.execute("""SELECT id,stage,tic,state,error,expires,updated FROM jobs
         WHERE state!='completed' ORDER BY state,created LIMIT 100""")
        ]
        stats = db.execute("""SELECT count(DISTINCT CASE WHEN stage='search' THEN tic END),
           sum(stage='preprocess'),max(updated) FROM jobs WHERE state='completed'""").fetchone()
        reports = []
        for row in db.execute("""SELECT r.id,r.created,m.comparison,j.state,r.manifest FROM runs r JOIN jobs j USING(id)
           JOIN dependencies d ON d.child=j.id AND d.position=0
           JOIN results m ON m.job=d.parent ORDER BY r.created DESC"""):
            reports.append(
                dict(
                    id=row["id"],
                    created=row["created"],
                    sectors=[
                        p["sector"] for p in json.loads(row["manifest"])["products"]
                    ],
                    state=row["state"],
                    **json.loads(row["comparison"]),
                )
            )
        events = [
            dict(r)
            for r in db.execute("SELECT * FROM events ORDER BY id DESC LIMIT 10")
        ]
    age = time.time() - float(settings.get("heartbeat", 0))
    return dict(
        version=__version__,
        mode="development controls",
        ai_requests=0,
        worker=settings.get("status", "unknown")
        if age < 120
        else "no recent heartbeat",
        paused=settings.get("pause") == "1",
        jobs=counts,
        stars=stats[0],
        observations=stats[1] or 0,
        last_checkpoint=stats[2],
        last_backup=settings.get("last_backup"),
        active=active,
        memory_percent=psutil.virtual_memory().percent,
        disk_free_gib=round(psutil.disk_usage(store.root).free / 2**30, 1),
        reports=reports,
        archive=cursors,
        events=events,
    )


def create_app(store):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.get("/", response_class=HTMLResponse)
    def home():
        return HTMLResponse(
            Path(__file__).with_name("index.html").read_text(),
            headers={
                "Content-Security-Policy": "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
            },
        )

    @app.get("/api/status")
    def view():
        return status(store)

    @app.get("/reports/{key}")
    def report(key: str):
        with store.db() as db:
            row = db.execute(
                "SELECT digest FROM jobs WHERE id=? AND stage='report' AND state='completed'",
                (key,),
            ).fetchone()
        if not row:
            raise HTTPException(404)
        path = store.artifact(row[0])
        if not path.is_file() or sha(path) != row[0]:
            raise HTTPException(503)
        return FileResponse(path, filename=f"control-{key[:12]}.zip")

    return app
