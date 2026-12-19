import time
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from exoseeker import experiment
from exoseeker.api import create_app
from exoseeker.store import Store


def calibration(tmp_path, monkeypatch):
    store = Store(tmp_path / "store")
    test = experiment.Calibration(store, Path.cwd().resolve())
    test.output = tmp_path / "experiment"
    monkeypatch.setattr(experiment, "register_writer", lambda *args: None)
    child = Mock()
    child.poll.return_value = None
    monkeypatch.setattr(experiment.subprocess, "Popen", Mock(return_value=child))
    return test, child


def test_calibration_pause_and_restart(tmp_path, monkeypatch):
    test, child = calibration(tmp_path, monkeypatch)
    assert test.args[-1] == "4638"
    assert test.env["OMP_NUM_THREADS"] == "1"
    assert not [k for k in test.env if "TOKEN" in k or "KEY" in k]
    test.tick("disk reserve", time.time())
    assert not test.child
    test.tick("", time.time())
    assert test.child is child and test.state == "running"
    test.tick("", time.time())
    experiment.subprocess.Popen.assert_called_once()
    test.store.set("study_pause", "1")
    test.tick("", time.time())
    child.terminate.assert_called_once()
    assert test.state == "paused" and not test.child
    test.store.set("study_pause", "0")
    (test.output / "PAUSE").touch()
    test.tick("", time.time())
    assert not test.child
    (test.output / "PAUSE").unlink()
    test.tick("", time.time())
    assert experiment.subprocess.Popen.call_count == 2
    test.close()
    assert test.state == "stopped"


def test_calibration_failure_cap_and_defer(tmp_path, monkeypatch):
    test, child = calibration(tmp_path, monkeypatch)
    now = time.time()
    test.tick("", now)
    child.poll.return_value = 75
    test.tick("", now)
    assert test.failures == 0 and test.due > now
    child.poll.return_value = 1
    for _ in range(4):
        test.tick("", test.due + 1)
        test.tick("", test.due + 1)
    test.tick("", test.due + 1)
    assert test.failures == 4 and test.state.startswith("quarantined")
    assert experiment.subprocess.Popen.call_count == 5
    assert test.store.setting("study_failures") == "4"


def test_done_study_stays_done(tmp_path, monkeypatch):
    test, _ = calibration(tmp_path, monkeypatch)
    monkeypatch.setattr(test, "capture", lambda: 4638)
    now = time.time()
    test.tick("", now)
    test.tick("", now + 400)
    assert test.state == "complete"
    assert float(test.store.setting("study_finished")) == now
    experiment.subprocess.Popen.assert_not_called()
    with pytest.raises(ValueError):
        experiment.command(Path("relative"), test.store)


def test_study_management_is_separate(tmp_path):
    store = Store(tmp_path)
    base = "http://127.0.0.1"
    with TestClient(create_app(store), base_url=base) as api:
        assert api.post("/api/calibration/pause").status_code == 403
        for op, want in [("pause", True), ("resume", False)]:
            assert api.post(
                "/api/calibration/" + op,
                headers={"Origin": base, "X-ExoSeeker": "review"},
            ).json() == dict(paused=want)
            s = api.get("/api/status").json()
            assert s["calibration"]["paused"] == want and not s["paused"]
            assert not s["jobs"]
