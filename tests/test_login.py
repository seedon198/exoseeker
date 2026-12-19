import os
import plistlib

import pytest

from exoseeker import login
from exoseeker.store import Store


def test_launchd_recognition_and_management(tmp_path, monkeypatch):
    home = tmp_path / "home"
    store = Store(tmp_path / "root")
    exe = tmp_path / "bin/exoseeker"
    base = home / "Library/LaunchAgents"
    base.mkdir(parents=True)
    backup = tmp_path / "backups"
    assert not login.installed(store.root, home, exe)
    for role, extra in [
        ("worker", ["--backup-dir", str(backup)]),
        ("dashboard", ["--port", "8766"]),
    ]:
        label = "local.exoseeker." + role
        path = base / (label + ".plist")
        path.write_bytes(
            plistlib.dumps(
                dict(
                    KeepAlive=True,
                    Label=label,
                    ProgramArguments=[
                        str(exe),
                        "--root",
                        str(store.root),
                        role,
                        *extra,
                    ],
                )
            )
        )
        path.chmod(0o600)
    units = login.installed(store.root, home, exe)
    assert set(units) == {"worker", "dashboard"}
    assert not login.installed(tmp_path / "elsewhere", home, exe)
    called = []

    def ctl(action, *args):
        called.append((action, *args))
        assert args[0].startswith("gui/" + str(os.getuid()))
        return 0, "pid = 42"

    monkeypatch.setattr(login, "_ctl", ctl)
    store.set("worker_pid", "42")
    store.set("heartbeat", str(login.time.time()))
    for port, offline in [(8765, False), (8766, True)]:
        with pytest.raises(RuntimeError):
            login.manage(store, units, "start", port, backup, offline, lambda _: True)
    assert not called
    out = login.manage(store, units, "start", 8766, backup, False, lambda _: True)
    assert out["dashboard"] == out["worker"] == 42
    assert all(r[0] == "print" for r in called)
    login.manage(store, units, "stop", 8766, None, False, lambda _: False)
    assert [r[1].split(".")[-1] for r in called if r[0] == "bootout"] == [
        "dashboard",
        "worker",
    ]
    path.chmod(0o666)
    with pytest.raises(RuntimeError, match="permissions"):
        login.installed(store.root, home, exe)
