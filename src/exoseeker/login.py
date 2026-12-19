"""Start and boot out an installed pair of ExoSeeker user services on macOS."""

import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path


def installed(root, home=None, exe=None):
    """Ignore unrelated units. Only manage our exact command, owner and store."""
    if home is None and sys.platform != "darwin":
        return {}
    home = home or Path.home()
    exe = exe or Path(sys.executable).parent / "exoseeker"
    units = {}
    for role in ("worker", "dashboard"):
        label = "local.exoseeker." + role
        path = home / "Library" / "LaunchAgents" / (label + ".plist")
        if path.is_symlink() or not path.is_file():
            continue
        if path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o022:
            raise RuntimeError("Unexpected LaunchAgent permissions")
        with path.open("rb") as stream:
            unit = plistlib.load(stream)
        args = unit.get("ProgramArguments", [])
        prefix = [str(exe), "--root", str(root), role]
        if args[:4] != prefix:
            continue
        if unit.get("Label") != label or "Program" in unit or not unit.get("KeepAlive"):
            raise RuntimeError("Unexpected ExoSeeker LaunchAgent definition")
        opts = args[4:]
        if role == "worker":
            if (
                len(opts) not in (2, 4)
                or (
                    len(opts) == 4
                    and opts[2:] != ["--calibration-project", str(exe.parents[2])]
                )
                or opts[0] != "--backup-dir"
                or not Path(opts[1]).is_absolute()
            ):
                raise RuntimeError("Unexpected worker options")
        elif opts and (
            len(opts) != 2 or opts[0] != "--port" or not str(opts[1]).isdigit()
        ):
            raise RuntimeError("Unexpected dashboard options")
        units[role] = (path, label, opts)
    if len(units) == 1:
        raise RuntimeError(
            "Only one matching LaunchAgent found. Use launchctl for this service."
        )
    return units


def _ctl(*args):
    proc = subprocess.run(
        ["/bin/launchctl", *args], capture_output=True, text=True, timeout=30
    )
    return proc.returncode, proc.stdout


def manage(store, units, action, port, backup_dir, offline, listening):
    domain = "gui/" + str(os.getuid())
    if action == "start":
        if offline or (
            backup_dir and Path(backup_dir).resolve() != Path(units["worker"][2][1])
        ):
            raise RuntimeError("Worker options differ from the installed LaunchAgent")
        opts = units["dashboard"][2]
        if port != (int(opts[1]) if opts else 8765):
            raise RuntimeError("Use the port configured in the installed LaunchAgent")
    status = {"manager": "launchd"}
    order = ("worker", "dashboard") if action == "start" else ("dashboard", "worker")
    for role in order:
        path, label, _ = units[role]
        target = domain + "/" + label
        loaded = _ctl("print", target)[0] == 0
        if action == "stop":
            if loaded and _ctl("bootout", target)[0]:
                raise RuntimeError("Could not unload " + label)
            status[role] = "stopped" if loaded else "already stopped"
            continue
        if not loaded and _ctl("bootstrap", domain, str(path))[0]:
            raise RuntimeError("Could not load " + label)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            code, info = _ctl("print", target)
            pid = next(
                (
                    line.strip().split(" = ")[1]
                    for line in info.splitlines()
                    if line.strip().startswith("pid = ")
                ),
                None,
            )
            if code == 0 and pid and pid.isdigit():
                if role == "worker":
                    ready = (
                        store.setting("worker_pid") == pid
                        and time.time() - float(store.setting("heartbeat", "0")) < 120
                    )
                else:
                    ready = listening(port)
                if ready:
                    status[role] = int(pid)
                    break
            time.sleep(0.25)
        else:
            raise RuntimeError("LaunchAgent readiness timed out for " + label)
    if action == "start":
        status["url"] = f"http://127.0.0.1:{port}/"
    return status
