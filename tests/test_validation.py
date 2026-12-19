import io
import json
import os
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from exoseeker.api import create_app
from exoseeker.backup import backup, restore
from exoseeker.store import Store
from exoseeker.validation import attach, latest, paired


def test_damaged_trial_refused(tmp_path):
    p = tmp_path / "summary.json"
    p.write_text('{"sha256":"bad","recipe":".."}')
    with pytest.raises(ValueError):
        paired(tmp_path, Path("config"), Store(tmp_path / "tmp"))
    with pytest.raises(ValueError):
        attach(Store(tmp_path / "tmp"), "discovery", tmp_path, "config")


@pytest.mark.skipif(
    not all(
        os.getenv(k)
        for k in ("EXOSEEKER_TEST_DATA", "EXOSEEKER_PILOT", "EXOSEEKER_PAIRED")
    ),
    reason="explicit verified control and two study directories required",
)
def test_validation_archives_independent_and_complete(tmp_path):
    source = Store(os.environ["EXOSEEKER_TEST_DATA"])
    store = Store(
        restore(backup(source, tmp_path / "backup", record=False), tmp_path / "store")
    )

    def counts():
        with store.db() as db:
            return [
                db.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
                for name in ("jobs", "attempts", "runs", "reviews", "signal_origins")
            ]

    before = counts()
    records = {}
    for k in ["pilot", "paired"]:
        folder = Path(os.environ["EXOSEEKER_" + k.upper()])
        result = attach(store, k, folder, Path("config"))
        assert attach(store, k, folder, Path("config")) == result
        records[k] = result
    assert before == counts()
    assert not store.verify()
    new = Store(restore(backup(store, tmp_path / "backup"), tmp_path / "restored"))
    assert not new.verify()
    with TestClient(create_app(new), base_url="http://127.0.0.1") as api:
        studies = api.get("/api/status").json()["studies"]
        assert len(studies["pilot"]["report"]["cases"]) == 12
        assert studies["paired"]["report"]["injections"] == 80
        for study, row in records.items():
            key = row["id"]
            response = api.get("/studies/" + key)
            assert response.status_code == 200
            with zipfile.ZipFile(io.BytesIO(response.content)) as z:
                assert z.testzip() is None
                meta = json.loads(z.read("manifest.json"))
                assert meta["id"] == key and len(meta["files"]) == row["files"]
                assert all("review" not in name for name in z.namelist())
        with new.db(True) as db:
            db.execute("UPDATE validation_records SET report='{}' WHERE study='paired'")
            assert latest(db)["paired"]["error"]
        assert new.verify()
        assert api.get("/studies/" + records["paired"]["id"]).status_code == 503
        with pytest.raises(ValueError):
            backup(new, tmp_path / "bad")


def test_schema9_preserves_every_study_and_reference(tmp_path):
    import sqlite3

    from exoseeker.store import SCHEMA

    with sqlite3.connect(tmp_path / "state.sqlite") as db:
        for file in [SCHEMA, *(SCHEMA.with_name(f"{i:03}.sql") for i in range(2, 9))]:
            db.executescript(file.read_text())
        db.execute("PRAGMA foreign_keys=ON")
        row = ("a" * 64, "paired", 1.5, "{}", "{}")
        ref = (row[0], "summary.json", "b" * 64, 2)
        db.execute("INSERT INTO validation_records VALUES (?,?,?,?,?)", row)
        db.execute("INSERT INTO validation_files VALUES (?,?,?,?)", ref)
    store = Store(tmp_path)
    with store.db() as db:
        assert tuple(db.execute("SELECT * FROM validation_records").fetchone()) == row
        assert tuple(db.execute("SELECT * FROM validation_files").fetchone()) == ref
        assert db.execute("PRAGMA user_version").fetchone()[0] >= 9
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(
                "INSERT INTO validation_files VALUES (?,?,?,?)",
                ("c" * 64, "file", "b" * 64, 1),
            )


@pytest.mark.parametrize("study", ["single", "multi"])
def test_pinned_control_exports_and_corruption(tmp_path, study):
    folder = os.getenv("EXOSEEKER_" + study.upper())
    if not folder:
        pytest.skip("requires the verified control directory")
    store = Store(tmp_path / "source")
    result = attach(store, study, folder, "config")
    assert result == attach(store, study, folder, "config")
    copy = Store(restore(backup(store, tmp_path / "snap"), tmp_path / "restored"))
    with TestClient(create_app(copy), base_url="http://127.0.0.1") as api:
        status = api.get("/api/status").json()
        assert not status["reports"] and not status["jobs"]
        report = status["studies"][study]["report"]
        if study == "single":
            assert report["score"]["primary"]["primary_success"]
            assert "period" not in report["blind"]["primary"]["peaks"][0]
        else:
            assert len(report["recovered"]) == 3
        url = "/studies/" + result["id"]
        with zipfile.ZipFile(io.BytesIO(api.get(url).content)) as z:
            files = json.loads(z.read("manifest.json"))["files"]
            assert len(files) == result["files"]
            assert json.loads(z.read("report.json")) == report
            (plot,) = [f for f in files if f["name"].endswith(".png")]
            assert z.read(plot["name"]) == api.get(url + "/plot.png").content
            assert z.testzip() is None
        copy.artifact(plot["digest"]).write_bytes(b"unit corruption")
        assert api.get(url + "/plot.png").status_code == 503
        assert api.get(url).status_code == 503
        assert copy.verify()
        assert not store.verify()
