import os
import subprocess
import sys
import time
from pathlib import Path

import psutil

from exoseeker import backup, experiment, worker
from exoseeker.store import Store, encode


def test_scheduled_failure_and_completion_have_independent_deadlines(
    tmp_path, monkeypatch
):
    store = Store(tmp_path / "s")
    directory = tmp_path / "snap"
    now = time.time()
    assert worker.scheduled_backup(store, directory, 2, now, 0)
    assert len(list(directory.glob("*/manifest.json"))) == 1
    store.set("study_finished", str(now + 50))
    assert not worker.scheduled_backup(store, directory, 1, now + 55, 0)
    assert store.setting("backup_failures") == "1"
    assert worker.scheduled_backup(store, directory, 2, now + 60, 0)
    assert len(list(directory.glob("*/manifest.json"))) == 1
    assert worker.scheduled_backup(store, directory, 2, now + 356, 0)
    assert len(list(directory.glob("*/manifest.json"))) == 2
    assert store.setting("backup_failures") == "0"
    assert not worker.scheduled_backup(store, directory, 10, now + 86400 * 2, 10**12)
    restored = Store(backup.restore(sorted(directory.iterdir())[-1], tmp_path / "copy"))
    assert not restored.setting("backup_retry") and not restored.setting(
        "backup_success"
    )


def test_recover_managed_writer_and_refuse_other_processes(tmp_path):
    store = Store(tmp_path / "root")
    cmd = [sys.executable, "-c", "import time;time.sleep(20)"]
    args = ["/usr/bin/nice", "-n", "10", *cmd]
    with subprocess.Popen(cmd, cwd=tmp_path) as child:
        try:
            experiment.register_writer(store, child)
            adopted = experiment.previous_writer(store, tmp_path, args)
            assert adopted and adopted.poll() is None
            assert not experiment.previous_writer(store, Path.cwd(), args)
            assert not experiment.previous_writer(store, tmp_path, args + ["other"])
            p = psutil.Process(child.pid)
            store.set(
                "study_child", encode(dict(pid=child.pid, birth=p.create_time() - 1))
            )
            assert not experiment.previous_writer(store, tmp_path, args)
            # Truly unrelated process with matching birth but different command.
            store.set(
                "study_child",
                encode(dict(pid=os.getpid(), birth=psutil.Process().create_time())),
            )
            assert not experiment.previous_writer(store, tmp_path, args)
            adopted.terminate()
            child.wait(timeout=3)
            assert adopted.poll() == 0
        finally:
            if child.poll() is None:
                child.terminate()


def test_dashboard_backups_only_queue_bounded_worker_requests(tmp_path):
    from fastapi.testclient import TestClient

    from exoseeker.api import create_app

    store = Store(tmp_path / "store")
    directory = tmp_path / "snapshots"
    headers = {"Origin": "http://127.0.0.1", "X-ExoSeeker": "review"}
    with TestClient(create_app(store), base_url="http://127.0.0.1") as client:
        assert client.post("/api/backup").status_code == 403
        assert client.post("/api/backup", headers=headers).status_code == 409
        store.set("backup_cap", "2")
        store.set("worker_pid", str(os.getpid()))
        store.set("heartbeat", str(time.time()))
        assert worker.scheduled_backup(store, directory, 2, time.time() - 60, 0)
        request = client.post("/api/backup", headers=headers).json()
        assert request["pending"]
        assert len(list(directory.iterdir())) == 1
        assert request == client.post("/api/backup", headers=headers).json()
        assert client.get("/api/status").json()["backups"] == request
        assert worker.scheduled_backup(store, directory, 2, time.time(), 0)
        assert len(list(directory.iterdir())) == 2
        state = client.get("/api/status").json()["backups"]
        assert state["count"] == 2 and not state["pending"] and not state["failures"]
        assert client.post("/api/backup", headers=headers).status_code == 409
        for snap in directory.iterdir():
            restored = Store(backup.restore(snap, tmp_path / snap.name))
            assert not restored.setting("backup_request")
            assert not restored.setting("backup_cap")
