"""Offline session lifecycle using temporary stores and ephemeral ports."""

import json
import socket
from pathlib import Path

import psutil
import pytest

from exoseeker import local
from exoseeker.store import Store


def test_launch_and_stop_once(tmp_path, monkeypatch):
    store = Store(tmp_path / "test")
    # Exercise the new source even when the installed wheel predates this checkout.
    monkeypatch.chdir(Path(local.__file__).resolve().parents[1])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    try:
        first = local.manage(store, "start", port, offline=True)
        assert local.listening(port)
        assert store.setting("worker_pid") == str(first["worker"])
        assert local.manage(store, "start", port, offline=True) == first
        with pytest.raises(RuntimeError, match="changing worker"):
            local.manage(store, "start", port)
        assert local.listening(port)
    finally:
        local.manage(store, "stop")
    assert not local.listening(port)
    assert store.setting("status") == "stopped"
    assert set(local.manage(store, "stop").values()) == {"not managed"}


def test_failed_start_rolls_back_only_new_services(tmp_path, monkeypatch):
    store = Store(tmp_path / "test")
    monkeypatch.chdir(Path(local.__file__).resolve().parents[1])
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    actual = local.launch

    def start_or_fail(store, role, options, port):
        if role == "worker":
            raise RuntimeError("simulated worker startup failure")
        return actual(store, role, options, port)

    monkeypatch.setattr(local, "launch", start_or_fail)
    try:
        with pytest.raises(RuntimeError, match="simulated"):
            local.manage(store, "start", port, offline=True)
        assert not local.listening(port)
        assert not list(store.root.glob("*.session.json"))
    finally:
        local.manage(store, "stop")


def test_stale_session_never_stops_an_unrelated_process(tmp_path):
    store = Store(tmp_path / "test")
    p = psutil.Process()
    record = {"birth": p.create_time(), "pid": p.pid, "options": []}
    assert local.process_for(store.root, "dashboard", record) is None
    (store.root / "dashboard.session.json").write_text(json.dumps(record))
    assert local.manage(store, "stop")["dashboard"] == "not managed"


def test_temporary_snapshots_leave_operational_backup_history_unchanged(tmp_path):
    from exoseeker.backup import backup, check_snapshot

    store = Store(tmp_path / "test")
    original = backup(store, tmp_path / "backups")
    last = store.setting("last_backup")
    scratch = backup(store, tmp_path / "test_snapshots", record=False)
    assert last and store.setting("last_backup") == last
    assert check_snapshot(scratch)
    with store.db() as db:
        assert [
            r[0] for r in db.execute("SELECT detail FROM events WHERE action='backup'")
        ] == [str(original)]
