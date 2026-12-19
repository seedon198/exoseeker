"""Render and check an ExoSeeker user service. Only --install writes a unit."""

import argparse
import os
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
EXE = PROJECT / ".venv/bin/exoseeker"
NATIVE = {"darwin": "launchd", "linux": "systemd"}.get(sys.platform)
ENV = {
    "MPLBACKEND": "Agg",
    "OPENBLAS_NUM_THREADS": "1",
    "OMP_NUM_THREADS": "1",
    "PYTHONUNBUFFERED": "1",
}


def location(manager, role):
    if manager == "launchd":
        return Path.home() / f"Library/LaunchAgents/local.exoseeker.{role}.plist"
    home = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    if not Path(home).is_absolute():
        raise ValueError("XDG_CONFIG_HOME must be absolute")
    return Path(home) / f"systemd/user/exoseeker-{role}.service"


def render(manager, name, argv):
    if manager == "launchd":
        return plistlib.dumps(
            {
                "Label": name,
                "ProgramArguments": argv,
                "WorkingDirectory": str(PROJECT),
                "EnvironmentVariables": ENV,
                "KeepAlive": True,
                "ThrottleInterval": 60,
                "ExitTimeOut": 180,
                "Umask": 0o077,
            }
        )

    # Quote each argument independently. Avoid systemd specifiers, environment
    # expansion and line continuation in both ExecStart and WorkingDirectory.
    if any(any(ch in arg for ch in '"\\%$') for arg in argv):
        raise ValueError("Choose Linux paths without double quotes, backslash, % or $")
    command = " ".join(f'"{arg}"' for arg in argv)
    env = " ".join(f"{k}={v}" for k, v in ENV.items())
    return f"""[Unit]
Description=ExoSeeker {name}

[Service]
Type=simple
WorkingDirectory={PROJECT}
ExecStart={command}
Environment={env}
UMask=0077
Restart=always
RestartSec=60s
TimeoutStopSec=180s

[Install]
WantedBy=default.target
""".encode()


def verify(manager, destination, data):
    if manager != NATIVE:
        print(
            "Cross-platform preview only. Run native checks on the target OS.",
            file=sys.stderr,
        )
        return
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / destination.name
        path.write_bytes(data)
        command = (
            ["/usr/bin/plutil", "-lint"]
            if manager == "launchd"
            else ["systemd-analyze", "--user", "verify"]
        )
        subprocess.run([*command, str(path)], check=True, stdout=sys.stderr)


def install(path, data):
    """Publish once without following or replacing an existing unit."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent) as tmp:
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
        os.link(tmp.name, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("worker", "dashboard"))
    parser.add_argument(
        "--root", required=True, type=Path, help="Persistent data directory"
    )
    parser.add_argument(
        "--backup-dir", type=Path, help="Separate directory for worker backups"
    )
    parser.add_argument(
        "--port", type=int, help="Override the loopback port for dashboard only"
    )
    parser.add_argument(
        "--calibration",
        action="store_true",
        help="Opt the worker into the bounded local calibration",
    )
    parser.add_argument("--manager", choices=("launchd", "systemd"), default=NATIVE)
    parser.add_argument(
        "--install",
        action="store_true",
        help="Write a new native unit without starting it",
    )
    args = parser.parse_args()
    if not args.manager:
        parser.error("Specify --manager to preview on this platform")
    if (args.role == "worker") != bool(args.backup_dir):
        parser.error("Only worker requires --backup-dir")
    if args.install and (args.manager != NATIVE or os.geteuid() == 0):
        parser.error("Install as a regular user on the target OS")
    try:
        if not EXE.is_file() or not os.access(EXE, os.X_OK):
            raise ValueError("Run uv sync --locked --no-editable in the project first")
        root = args.root.expanduser().resolve()
        argv = [str(EXE), "--root", str(root), args.role]
        if args.port is not None:
            if args.role != "dashboard" or not 1024 <= args.port <= 65535:
                raise ValueError(
                    "Only a dashboard accepts --port between 1024 and 65535"
                )
            argv.extend(["--port", str(args.port)])
        paths = [root]
        if args.backup_dir:
            backup = args.backup_dir.expanduser().resolve()
            if root.is_relative_to(backup) or backup.is_relative_to(root):
                raise ValueError(
                    "Choose separate non-nested data and backup directories"
                )
            argv.extend(["--backup-dir", str(backup)])
            paths.append(backup)
        if args.calibration:
            if (
                args.role != "worker"
                or not (PROJECT / "experiments/calibration/run.py").is_file()
            ):
                raise ValueError(
                    "Calibration requires a worker and the matching experiment code"
                )
            argv.extend(["--calibration-project", str(PROJECT)])
        if not all(arg.isprintable() for arg in argv):
            raise ValueError("Paths cannot contain control characters")
        for path in paths:
            if path.exists() and not (
                path.is_dir() and os.access(path, os.W_OK | os.X_OK)
            ):
                raise ValueError(f"Directory is unavailable for writing: {path}")
        if args.manager == "launchd" and any(
            path.is_relative_to(Path.home() / directory)
            for path in [PROJECT, *paths]
            for directory in ("Documents", "Desktop", "Downloads")
        ):
            print(
                "macOS may block protected folders for background jobs. See docs/services.md.",
                file=sys.stderr,
            )
        target = location(args.manager, args.role)
        data = render(args.manager, target.stem, argv)
        verify(args.manager, target, data)
        if args.install:
            # Argparse checks the actual installed executable without running a task.
            subprocess.run([*argv, "--help"], check=True, stdout=subprocess.DEVNULL)
            install(target, data)
            print(f"Installed {target}. No service manager command issued.")
        else:
            print(f"Preview for {target}", file=sys.stderr)
            sys.stdout.buffer.write(data)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
