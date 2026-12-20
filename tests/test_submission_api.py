import io
import json
import os
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from exoseeker.api import create_app
from exoseeker.backup import restore
from exoseeker.store import Store

HEADERS = {"Origin": "http://localhost", "X-ExoSeeker": "review"}
ENTRY = dict(
    revision=0,
    evidence_id="0" * 64,
    stage="investigating",
    note="Private-23851-<img>",
    reference="Private-49733",
)


def client(store):
    return TestClient(create_app(store), base_url="http://localhost")


def test_no_reports_no_write_or_release(tmp_path):
    store = Store(tmp_path)
    path = "/api/submissions/" + "0" * 64
    with client(store) as api:
        assert api.get(path).status_code == 404
        assert api.post(path, json=ENTRY).status_code == 403
        for invalid in (
            {"revision": True},
            {"note": " "},
            {"evidence_id": "../file"},
            {"publish": True},
        ):
            assert (
                api.post(path, json=ENTRY | invalid, headers=HEADERS).status_code == 422
            )
        assert api.post(path, json=ENTRY, headers=HEADERS).status_code == 404
        assert (
            api.post(path + "/submit", json=ENTRY, headers=HEADERS).status_code == 404
        )
    with store.db() as db:
        assert (
            db.execute(
                "SELECT 1 FROM sqlite_master WHERE name LIKE 'casebook%'"
            ).fetchone()
            is None
        )


def params(record):
    return {k: record[k] for k in ("revision", "as_of", "evidence_id")}


def test_rehearse_real_controls(tmp_path):
    snapshot = os.environ.get("EXOSEEKER_PAIRED_SNAPSHOT")
    if not snapshot:
        pytest.skip("Requires private validated TESS store snapshot")
    store = Store(restore(Path(snapshot), tmp_path / "copy"))
    with client(store) as api:
        reports = api.get("/api/status").json()["reports"]
        assert reports
        for run in reports:
            key = run["id"]
            path = "/api/submissions/" + key
            draft = "/submissions/" + key + "/draft.zip"
            initial = api.get(path).json()
            assert initial["run"] == key and not initial["external_release"]
            assert initial["blockers"]
            if initial["windows"]:
                assert run["reference"]["name"] == "WASP-4 b"
            previous = params(initial)
            body = ENTRY | dict(
                revision=initial["revision"], evidence_id=initial["evidence_id"]
            )
            for illegal in ["confirmed", "published", "submitted", "registered"]:
                assert (
                    api.post(
                        path, headers=HEADERS, json=body | dict(stage=illegal)
                    ).status_code
                    == 422
                )
            saved = api.post(path, headers=HEADERS, json=body)
            assert saved.status_code == 200, saved.text
            record = saved.json()
            assert record["cases"][0]["run"] == key
            assert record["cases"][0]["stage"] == ENTRY["stage"]
            assert ENTRY["note"] not in json.dumps(record["cases"])
            assert record["history"][-1]["note"] == ENTRY["note"]
            assert record["evidence_id"] == initial["evidence_id"]
            assert record["revision"] == initial["revision"] + 1
            assert api.post(path, headers=HEADERS, json=body).status_code == 409
            assert api.get(draft, params=previous).status_code == 409
            query = params(record)
            for change in [dict(evidence_id="0" * 64), dict(as_of=0)]:
                assert api.get(draft, params=query | change).status_code == 409
            downloaded = api.get(draft, params=query)
            assert downloaded.status_code == 200, downloaded.text[:100]
            assert api.get(draft, params=query).content == downloaded.content
            with zipfile.ZipFile(io.BytesIO(downloaded.content)) as z:
                assert z.testzip() is None
                assert z.read("evidence.zip") == api.get("/reports/" + key).content
                assert (
                    json.loads(z.read("dossier.json"))["assessment"]["checks"]
                    == record["checks"]
                )
                assert all(b"Private-" not in z.read(n) for n in z.namelist())
            assert api.get(path).json()["history"] == record["history"]
        assert api.get("/api/status").json()["reports"] == reports
        # The bytes and history must also agree after reopening. Removing a
        # supplement here affects only the disposable restored database.
        with store.db(True) as db:
            digest = db.execute(
                "SELECT digest FROM jobs WHERE id=?", (key,)
            ).fetchone()[0]
            assert db.execute("DELETE FROM evidence_links WHERE run=?", (key,)).rowcount
    with client(Store(store.root)) as api:
        fresh = api.get(path).json()
        assert fresh["history"] == record["history"]
        assert fresh["stale"] and fresh["evidence_id"] != record["evidence_id"]
        assert api.get(draft, params=query).status_code == 409
        assert (
            api.post(
                path, json=body | dict(revision=record["revision"]), headers=HEADERS
            ).status_code
            == 409
        )
        # Replace only the restored copy, even if the underlying filesystem
        # optimizes a restore using hard links.
        damaged = tmp_path / "tampered"
        damaged.write_bytes(b"corrupt")
        damaged.replace(store.artifact(digest))
        assert api.get(path).status_code == 503
        assert api.get(draft, params=params(fresh)).status_code == 503
        assert api.post(path, json=body, headers=HEADERS).status_code == 503
