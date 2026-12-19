"""POSIX session launch for a local worker and dashboard without login-item installation."""

import fcntl
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from tempfile import NamedTemporaryFile

import psutil

from . import login
from .store import encode, sync_dir


def process_for(root, role, record):
    """Never signal an untracked process, a recycled PID or another store's worker."""
    try:
        p = psutil.Process(record["pid"])
        if p.create_time() != record["birth"] or p.status() == psutil.STATUS_ZOMBIE:
            return None
        args = p.cmdline()
        if p.uids().real != os.getuid() or args[1:6] != [
            "-m",
            "exoseeker.cli",
            "--root",
            str(root),
            role,
        ]:
            return None
        return p
    except psutil.NoSuchProcess:
        return None


def listening(port):
    with socket.socket() as sock:
        sock.settimeout(0.15)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def launch(store, role, options, port):
    root = store.root
    if role == "dashboard" and listening(port):
        raise RuntimeError(
            f"Port {port} is already occupied. Use --port or the existing dashboard."
        )
    command = [
        sys.executable,
        "-m",
        "exoseeker.cli",
        "--root",
        str(root),
        role,
        *options,
    ]
    env = {
        k: v
        for k, v in os.environ.items()
        if k in ("HOME", "LANG", "LC_ALL", "PATH", "TMPDIR", "TZ")
    }
    env.update(
        PYTHONUNBUFFERED="1",
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MPLBACKEND="Agg",
    )
    with (root / f"{role}.session.log").open("ab") as log:
        child = subprocess.Popen(
            command,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            close_fds=True,
        )
    try:
        birth = psutil.Process(child.pid).create_time()
        record = dict(pid=child.pid, birth=birth, options=options)
        end = time.monotonic() + 30
        while time.monotonic() < end:
            if child.poll() is not None:
                raise RuntimeError(f"{role} did not start. Inspect {role}.session.log")
            ready = (
                listening(port)
                if role == "dashboard"
                else store.setting("worker_pid") == str(child.pid)
                and float(store.setting("heartbeat", "0")) >= birth
            )
            if ready:
                with NamedTemporaryFile(dir=root, mode="w", delete=False) as temp:
                    temp.write(encode(record))
                    temp.flush()
                    os.fsync(temp.fileno())
                os.replace(temp.name, root / f"{role}.session.json")
                sync_dir(root)
                return record
            time.sleep(0.2)
        raise TimeoutError(f"{role} startup timed out")
    except BaseException:
        if child.poll() is None:
            child.terminate()
        raise


def manage(store, action, port=8765, backup_dir=None, offline=False):
    root = store.root
    if not 1024 <= port <= 65535:
        raise ValueError("Use a port between 1024 and 65535")
    worker = ["--sync-hours", "0"] if offline else []
    if backup_dir:
        dest = Path(backup_dir).resolve()
        if dest == root or root in dest.parents:
            raise ValueError("Choose a backup destination outside the live store")
        worker.extend(["--backup-dir", str(dest)])
    status = {}
    with (root / "session.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        units = login.installed(root)
        if units:
            return login.manage(
                store, units, action, port, backup_dir, offline, listening
            )
        launched = []
        try:
            for role, options in [
                ("dashboard", ["--port", str(port)]),
                ("worker", worker),
            ]:
                path = root / f"{role}.session.json"
                record = json.loads(path.read_text()) if path.exists() else None
                p = process_for(root, role, record) if record else None
                if action == "stop":
                    if p:
                        try:
                            p.terminate()
                            p.wait(timeout=180)
                        except psutil.NoSuchProcess:
                            pass
                    path.unlink(missing_ok=True)
                    status[role] = "stopped" if p else "not managed"
                elif p:
                    if record["options"] != options:
                        raise RuntimeError(f"Stop before changing {role} options")
                    status[role] = p.pid
                else:
                    status[role] = launch(store, role, options, port)["pid"]
                    launched.append((role, path))
        except BaseException:
            # Leave pre-existing services alone, including a dashboard from a prior start.
            for role, path in reversed(launched):
                p = process_for(root, role, json.loads(path.read_text()))
                if p:
                    try:
                        p.terminate()
                        p.wait(timeout=180)
                    except psutil.NoSuchProcess:
                        pass
                path.unlink(missing_ok=True)
            raise
    if action == "start":
        status["url"] = f"http://127.0.0.1:{port}/"
    return status
