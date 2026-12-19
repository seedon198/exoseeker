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
