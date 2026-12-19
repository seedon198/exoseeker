"""Offline tests for the original five controls and any subsequent visits."""

import io
import logging
import os
import shutil
import signal
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from exoseeker import pipeline, science
from exoseeker.api import create_app, status
from exoseeker.backup import backup, restore
from exoseeker.store import Store, sha
from exoseeker.worker import step

pytestmark = pytest.mark.skipif(
    not os.environ.get("EXOSEEKER_TEST_DATA"),
    reason="set EXOSEEKER_TEST_DATA after real validation",
)
TIC = 100100827


@pytest.fixture
def live():
    path = Path(os.environ["EXOSEEKER_TEST_DATA"]).resolve()
    assert (path / "state.sqlite").is_file()
    return Store(path)


def test_controls_and_restore(live, tmp_path):
    assert not live.verify()
    stats = status(live)
    assert stats["stars"] == 4
    runs = stats["reports"]
    baseline = [r for r in runs if r["sectors"] in ([2], [2, 3])]
    assert {(r["tic"], tuple(r["sectors"])) for r in baseline} == {
        (TIC, (2,)),
        (TIC, (2, 3)),
        (402026209, (2,)),
        (8989778, (2,)),
        (9054370, (2,)),
    }
    assert (
        sorted(r["outcome"] for r in baseline)
        == ["exclude catalogued EB control"] * 2
        + ["known planet control recovered"] * 3
    )
    for r in baseline:
        assert bool(r["signal"]["flags"]) == (r["reference"]["kind"] == "EB")
    # Verify every stored report through backup/restore, including later visits.
    restored = Store(
        restore(backup(live, tmp_path / "backups", record=False), tmp_path / "new")
    )
    assert not restored.verify()
    assert status(restored)["reports"] == runs
    with TestClient(create_app(restored), base_url="http://localhost") as api:
        for r in runs:
            data = api.get("/reports/" + r["id"])
            with zipfile.ZipFile(io.BytesIO(data.content)) as z:
                assert z.testzip() is None
                assert "diagnostics.pdf" in z.namelist()
    assert restored.claim() is None


def test_hdu_corruption(live, tmp_path):
    path = tmp_path / "corrupt.fits"
    shutil.copyfile(
        live.artifact(next(iter(pipeline.CONTROLS[str(TIC)]["products"].values()))),
        path,
    )
    science.validate(path, TIC, 2)
    with pytest.raises(ValueError, match="observation"):
        science.validate(path, TIC, 3)
    with path.open("r+b") as f:
        f.seek(40000)
        byte = f.read(1)
        f.seek(40000)
        f.write(bytes([byte[0] ^ 1]))
    with pytest.raises(ValueError, match="checksum"):
        science.validate(path, TIC, 2)


def interrupt(store, stage):
    # Isolated subprocess. Download interruption is a partial local transfer.
    # Preprocessing pauses after median calculation but before normalization.
    code = """
import sys,time
from pathlib import Path
from exoseeker import pipeline,science
from exoseeker.store import Store
s=Store(sys.argv[1])
job=s.claim()
assert job["stage"]==sys.argv[2]
temp=s.objects/(job["owner"]+".part")
def ready():
    print("BARRIER",flush=True)
if job["stage"]=="download":
    temp.write_bytes(Path(sys.argv[3]).read_bytes()[:32768])
    ready()
    time.sleep(60)
elif job["stage"]=="preprocess":
    median=science.median_filter
    def pause(*a,**k):
        value=median(*a,**k)
        ready()
        time.sleep(60)
        return value
    science.median_filter=pause
else:
    original=science.BoxLeastSquares.autopower
    def power(*a,**k):
        ready()
        return original(*a,**k)
    science.BoxLeastSquares.autopower=power
pipeline.execute(s,job,temp)
s.publish(job,temp)
"""
    with store.db() as db:
        digest = db.execute(
            "SELECT json_extract(spec,'$.config.sha256') FROM jobs WHERE stage='download'"
        ).fetchone()[0]
    src = Path(os.environ["EXOSEEKER_TEST_DATA"]) / "objects" / digest
    with subprocess.Popen(
        [sys.executable, "-c", code, str(store.root), stage, str(src)],
        env={**os.environ, "PYTHONPATH": str(Path("src").resolve())},
        stdout=subprocess.PIPE,
        text=True,
    ) as proc:
        try:
            assert proc.stdout.readline().strip() == "BARRIER"
            if stage == "search":
                time.sleep(0.15)
            proc.kill()
            assert proc.wait(timeout=10) == -signal.SIGKILL
        finally:
            if proc.poll() is None:
                proc.kill()
    with store.db(True) as db:
        # Advance the lease only, avoiding 90 seconds of wall time per case.
        assert (
            db.execute("UPDATE jobs SET expires=0 WHERE state='running'").rowcount == 1
        )


def test_sigkill_replay_and_increment(live, tmp_path, monkeypatch):
    work = Store(tmp_path / "recovery")
    first = pipeline.schedule(work, TIC, [2])

    def offline(config, temp):
        shutil.copyfile(live.artifact(config["sha256"]), temp)
        assert sha(temp) == config["sha256"]

    monkeypatch.setattr(pipeline, "download", offline)
    interrupted = set()

    def drain():
        while True:
            with work.db() as db:
                row = db.execute(
                    "SELECT stage FROM jobs WHERE state='queued' ORDER BY created LIMIT 1"
                ).fetchone()
            if (
                row
                and row[0] in ("download", "preprocess", "search")
                and row[0] not in interrupted
            ):
                interrupt(work, row[0])
                interrupted.add(row[0])
            job = work.claim()
            if not job:
                return
            assert step(work, job, logging.getLogger("test"))["outcome"] == "completed"

    drain()
    assert len(interrupted) == 3
    work = Store(work.root)
    assert pipeline.schedule(work, TIC, [2]) == first
    assert work.claim() is None
    assert not work.verify()
    pipeline.schedule(work, TIC, [2, 3])
    drain()
    with work.db() as db:
        assert (
            db.execute(
                "SELECT count(*) FROM attempts WHERE outcome='abandoned'"
            ).fetchone()[0]
            == 3
        )
        assert (
            db.execute(
                "SELECT count(*) FROM attempts WHERE outcome='completed'"
            ).fetchone()[0]
            == 18
        )
        assert (
            db.execute("SELECT count(*) FROM jobs WHERE stage='preprocess'").fetchone()[
                0
            ]
            == 2
        )
    expected = {r["id"]: r["signal"] for r in status(live)["reports"]}
    results = status(work)["reports"]
    assert len(results) == 2
    assert all(r["signal"] == expected[r["id"]] for r in results)
    ref = pipeline.CONTROLS[str(TIC)]["reference"] | {"snapshot": "test revision"}
    pipeline.schedule(work, TIC, [2], reference=ref)
    drain()
    with work.db() as db:
        assert (
            db.execute("SELECT count(*) FROM jobs WHERE stage='search'").fetchone()[0]
            == 2
        )
        assert (
            db.execute("SELECT count(*) FROM jobs WHERE stage='compare'").fetchone()[0]
            == 3
        )


def test_partial_stream_resume_and_redirect_guard(live, tmp_path, monkeypatch):
    import requests
    from requests import Response

    work = Store(tmp_path / "paused")
    pipeline.schedule(work, TIC, [2])
    job = work.claim()
    content = live.artifact(
        next(iter(pipeline.CONTROLS[str(TIC)]["products"].values()))
    ).read_bytes()

    class Stream(Response):
        def iter_content(self, *args):
            if self.status_code == 200:
                yield content[:65536]
                raise requests.ConnectionError("disconnected mid-transfer")
            yield content[65536:]

    def get(self, url, **kwargs):
        r = Stream()
        r._content_consumed = True
        if "Range" in kwargs["headers"]:
            assert kwargs["headers"]["Range"] == "bytes=65536-"
            r.status_code = 206
            r.headers["Content-Range"] = (
                f"bytes 65536-{len(content) - 1}/{len(content)}"
            )
        else:
            r.status_code = 200
        return r

    monkeypatch.setattr(requests.Session, "get", get)
    assert "error" in step(work, job, logging.getLogger("test"))
    assert next(work.objects.glob("*.part")).stat().st_size == 65536
    with work.db(True) as db:
        db.execute("UPDATE jobs SET ready=0 WHERE state='retry_pending'")
    assert step(work, work.claim(), logging.getLogger("test"))["outcome"] == "completed"
    assert not list(work.objects.glob("*.part"))
    assert not work.verify()

    def redirect(*args, **kwargs):
        r = Response()
        r.status_code = 302
        r._content_consumed = True
        r.headers["Location"] = "http://127.0.0.1/internal"
        return r

    monkeypatch.setattr(requests.Session, "get", redirect)
    name, digest = next(iter(pipeline.CONTROLS[str(TIC)]["products"].items()))
    with pytest.raises(ValueError, match="redirect"):
        pipeline.download(dict(name=name, sha256=digest), tmp_path / "test")
