"""Researcher-requested checks use existing reports and isolated worker jobs."""

import io
import json
import logging
import os
import shutil
import sqlite3
import threading
import time
import zipfile
from contextlib import closing
from pathlib import Path

import pytest
import requests
from fastapi.testclient import TestClient

from exoseeker import api, budgets, pipeline, worker
from exoseeker.backup import required_digests
from exoseeker.store import Store, encode, identity, sha

ORIGIN = "http://127.0.0.1"
HEADERS = {"Origin": ORIGIN, "X-ExoSeeker": "review"}
TIC = 100100827


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def blocked(*args, **kwargs):
        pytest.fail("Follow-up tests may not contact remote services")

    monkeypatch.setattr(requests.Session, "request", blocked)


@pytest.mark.parametrize("check", ["catalog", "sensitivity"])
def test_request_needs_same_origin_and_completed_report(tmp_path, check):
    store = Store(tmp_path)
    run = pipeline.schedule(store, TIC, [2])
    url = f"/api/runs/{run}/request/{check}"
    with TestClient(api.create_app(store), base_url=ORIGIN) as client:
        for headers in [
            {"Origin": ORIGIN},
            {"X-ExoSeeker": "review"},
            HEADERS | {"Origin": "http://other.invalid"},
            HEADERS | {"Sec-Fetch-Site": "cross-site"},
        ]:
            assert client.post(url, headers=headers).status_code == 403
        assert client.post(url, headers=HEADERS).status_code == 409
        assert (
            client.post(
                f"/api/runs/missing/request/{check}", headers=HEADERS
            ).status_code
            == 409
        )
        assert (
            client.post(f"/api/runs/{run}/request/other", headers=HEADERS).status_code
            == 422
        )
        assert client.get("/api/status").json()["catalog_pending"] is False
    with store.db() as db:
        assert not db.execute("SELECT 1 FROM jobs WHERE stage='sensitivity'").fetchone()


def record_check(store, run, checked):
    summary = {"checks": []}
    with store.db(True) as db:
        db.execute(
            "INSERT INTO catalog_checks VALUES (?,?,?,?)",
            (identity([run, checked, summary]), run, checked, encode(summary)),
        )


@pytest.mark.parametrize("latest_is_attempt", [True, False])
def test_manual_catalog_coalesces_and_obeys_hourly_cooldown(
    tmp_path, latest_is_attempt
):
    store = Store(tmp_path)
    run = pipeline.schedule(store, TIC, [2])
    # Scheduling metadata only. This isolated fixture never enters the worker.
    with store.db(True) as db:
        db.execute(
            "UPDATE jobs SET state='completed',digest=? WHERE id=?", ("0" * 64, run)
        )
    last = time.time() - 10
    store.set("catalog_attempt", str(last if latest_is_attempt else last - 100))
    # Missing reports have their own automatic first-check cadence.
    attempt = float(store.setting("catalog_attempt"))
    assert not worker.catalog_due(store, attempt + 299, 7)
    assert worker.catalog_due(store, attempt + 300, 7)
    record_check(store, run, last - 100 if latest_is_attempt else last)
    assert not worker.catalog_due(store, last + 3600, 7)
    url = f"/api/runs/{run}/request/catalog"
    with TestClient(api.create_app(store), base_url=ORIGIN, headers=HEADERS) as client:
        for _ in range(2):
            assert client.post(url).json() == {"pending": True}
        assert client.get("/api/status").json()["catalog_pending"] is True
        with store.db() as db:
            assert (
                db.execute(
                    "SELECT count(*) FROM events WHERE action='catalog refresh requested'"
                ).fetchone()[0]
                == 1
            )
        assert not worker.catalog_due(store, last + 3599, 7)
        assert worker.catalog_due(store, last + 3600, 7)
        assert not worker.catalog_due(store, last + 3600, 0)
        checked = float(store.setting("catalog_request")) + 3600
        record_check(store, run, checked)
        assert client.get("/api/status").json()["catalog_pending"] is False
        assert not worker.catalog_due(store, checked + 3600, 7)
        assert worker.catalog_due(store, checked + 7 * 86400, 7)


def private_copy(tmp_path):
    source = Path(os.environ["EXOSEEKER_RETURN_STORE"]).resolve()
    assert not (source / "state.sqlite-wal").exists(), (
        "Use a closed, checkpointed source"
    )
    uri = (source / "state.sqlite").as_uri() + "?mode=ro&immutable=1"
    with (
        closing(sqlite3.connect(uri, uri=True)) as original,
        closing(sqlite3.connect(tmp_path / "state.sqlite")) as copy,
    ):
        original.backup(copy)
        objects = required_digests(copy)
    store = Store(tmp_path)
    for key in objects:
        # Never link the files. The corruption test must affect this copy only.
        shutil.copyfile(source / "objects" / key, store.artifact(key))
    assert not store.verify()
    return store


def attempts(store, sensitivity):
    with store.db() as db:
        return [
            tuple(row)
            for row in db.execute(
                """SELECT job,a.owner,outcome,a.digest FROM attempts a JOIN jobs j ON j.id=a.job
               WHERE (stage='sensitivity')=? ORDER BY a.started,a.owner""",
                (sensitivity,),
            )
        ]


@pytest.mark.skipif(
    not os.getenv("EXOSEEKER_RETURN_STORE"),
    reason="Requires quiescent return controls before the single-S29 request",
)
def test_wasp18_s29_followup_reuse_export_and_repair(tmp_path, monkeypatch):
    store = private_copy(tmp_path)
    monkeypatch.setattr(worker, "logging_setup", lambda _: logging.getLogger(__name__))
    monkeypatch.setattr(worker, "throttle", lambda *_: "")
    monkeypatch.setattr(budgets, "pressure", lambda *a, **kw: "")
    original = attempts(store, False)
    assert original
    other_checks = attempts(store, True)
    with TestClient(api.create_app(store), base_url=ORIGIN, headers=HEADERS) as client:

        def control():
            return next(
                r
                for r in client.get("/api/status").json()["reports"]
                if r["tic"] == TIC and r["sectors"] == [29]
            )

        before = control()
        assert before["sensitivity"] is None
        run = before["id"]
        url = f"/api/runs/{run}/request/sensitivity"
        archive = f"/reports/{run}"
        queued = client.post(url).json()
        job = queued["job"]
        assert queued["state"] == "queued" and client.post(url).json() == queued
        assert control()["sensitivity"] == queued | {"sha256": None, "report": None}
        with store.db() as db:
            (campaign,) = db.execute(
                "SELECT campaign FROM campaign_runs WHERE run=?", (run,)
            ).fetchone()
            base = db.execute("SELECT digest FROM jobs WHERE id=?", (run,)).fetchone()[
                0
            ]
            cfg = json.loads(
                db.execute("SELECT spec FROM jobs WHERE id=?", (job,)).fetchone()[0]
            )["config"]
        assert store.claim({campaign}) is None
        assert worker.run(store, threading.Event()) == 0
        completed = control()["sensitivity"]
        digest = completed["sha256"]
        path = store.artifact(digest)
        assert completed["state"] == "completed" and completed["job"] == job
        assert (
            sha(path) == digest and json.loads(path.read_bytes()) == completed["report"]
        )
        provenance = completed["report"]["provenance"]
        assert provenance["tic"] == TIC
        assert provenance["code_sha256"] == cfg["method_sha256"]
        assert provenance["science_sha256"] == cfg["science_sha256"]
        assert [item["sector"] for item in provenance["inputs"]] == [29]
        assert completed["report"]["outcome"] == before["outcome"]
        assert client.post(url).json() == {"job": job, "state": "completed"}
        assert worker.run(store, threading.Event()) == 0
        prior = attempts(store, True)
        assert prior[:-1] == other_checks
        recorded, _, outcome, saved = prior[-1]
        assert (recorded, outcome, saved) == (job, "completed", digest)

        with zipfile.ZipFile(io.BytesIO(client.get(archive).content)) as z:
            manifest = json.loads(z.read("supplement/manifest.json"))
            name = f"sensitivity/{digest}.json"
            assert manifest["run"] == run and manifest["base_report_sha256"] == base
            assert manifest["files"].count(name) == 1
            assert z.read("supplement/" + name) == path.read_bytes()

        path.write_bytes(b"deliberate corruption in private test copy")
        assert store.verify() == [job]
        assert client.get(archive).status_code == 503
        damaged = control()["sensitivity"]
        assert damaged["state"] == "integrity failure" and damaged["report"] is None
        assert worker.run(store, threading.Event()) == 0
        assert control() == before | {"sensitivity": completed}
        repaired = attempts(store, True)
        assert repaired[:-1] == prior
        assert repaired[-1][0] == job and repaired[-1][3] == digest
        assert attempts(store, False) == original
        assert sha(store.artifact(base)) == base and not store.verify()
