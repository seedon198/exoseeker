"""Exercise schema 12 and immutable study retention only in disposable stores."""

import hashlib
import io
import json
import os
import sqlite3
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from exoseeker.api import create_app
from exoseeker.backup import backup, restore
from exoseeker.store import SCHEMA, Store, encode, identity
from exoseeker.validation import SYSTEM_PINS, attach, latest, write_zip


def test_upgrade_keeps_existing_study_files(tmp_path):
    with sqlite3.connect(tmp_path / "state.sqlite") as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.executescript(SCHEMA.read_text())
        for i in range(2, 12):
            db.executescript(SCHEMA.with_name(f"{i:03d}.sql").read_text())
        old = []
        for i, study in enumerate(("pilot", "multi", "paired", "single")):
            key = f"{i:064d}"
            row = (key, study, 123.5, "{}", "{}")
            link = (key, "summary.json", "b" * 64, 2)
            db.execute("INSERT INTO validation_records VALUES (?,?,?,?,?)", row)
            db.execute("INSERT INTO validation_files VALUES (?,?,?,?)", link)
            old.append(row + link)
    store = Store(tmp_path)
    with store.db() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] >= 12
        assert [
            tuple(row)
            for row in db.execute(
                "SELECT * FROM validation_records JOIN validation_files ON record=id ORDER BY id"
            )
        ] == old
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(
                "INSERT INTO validation_records VALUES (?,?,?,?,?)",
                ("f" * 64, "unknown", 0, "{}", "{}"),
            )


def test_reject_missing_study_files_even_when_manifest_agrees(tmp_path):
    store = Store(tmp_path)
    link = dict(name="report.json", digest=hashlib.sha256(b"{}").hexdigest(), bytes=2)
    manifest = dict(study="prospective", files=[link])
    key = identity(manifest)
    with store.db(True) as db:
        db.execute(
            "INSERT INTO validation_records VALUES (?,?,?,?,?)",
            (key, "prospective", 1, encode(manifest), "{}"),
        )
        db.execute(
            "INSERT INTO validation_files VALUES (?,?,?,?)",
            (key, link["name"], link["digest"], 2),
        )
        assert latest(db)["prospective"]["error"]


@pytest.mark.skipif(
    not os.environ.get("EXOSEEKER_PROSPECTIVE"),
    reason="Needs original prospective study",
)
def test_zip_contains_original_inputs_and_isolated_cohorts(tmp_path):
    folder = Path(os.environ["EXOSEEKER_PROSPECTIVE"])
    source = Store(tmp_path / "source")
    receipt = attach(source, "prospective", folder, "config")
    assert receipt["files"] == 41
    assert attach(source, "prospective", folder, "config") == receipt
    assert not source.verify()
    restored = Store(restore(backup(source, tmp_path / "snap"), tmp_path / "restored"))
    with restored.db() as db:
        for table in ("jobs", "attempts", "runs", "reviews", "signal_origins"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM validation_records").fetchone()[0] == 1
        report = latest(db)["prospective"]["report"]
        assert report == json.loads((folder / "report.json").read_bytes())
        assert report["cohort"] == "evaluation" and not report["criterion_met"]
    with TestClient(create_app(restored), base_url="http://127.0.0.1") as api:
        study = api.get("/api/status").json()["studies"]["prospective"]
        assert study["report"] == report
        response = api.get("/studies/" + receipt["id"])
        assert response.status_code == 200
    stream = io.BytesIO(response.content)
    pins = SYSTEM_PINS["prospective"]
    with zipfile.ZipFile(stream) as z:
        assert z.testzip() is None
        assert set(z.namelist()) == set(pins) | {"manifest.json"}
        assert len([name for name in pins if name.endswith(".fits")]) == 12
        assert len([name for name in pins if name.startswith("config/")]) == 5
        for name, digest in pins.items():
            assert hashlib.sha256(z.read(name)).hexdigest() == digest
        assert (
            hashlib.sha256(z.read("calibration.json")).hexdigest()
            == report["calibration_sha256"]
        )
        assert len(json.loads(z.read("calibration.json"))["cases"]) == 4
    restored.artifact(pins["calibration.json"]).write_bytes(b"damaged temporary copy")
    with pytest.raises(ValueError, match="Checksum"):
        write_zip(restored, receipt["id"], io.BytesIO())
    assert restored.verify()
    assert not source.verify()
