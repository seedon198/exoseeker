import argparse
import json
import os
import signal
import threading
from pathlib import Path

from .store import Store


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(
        prog="exoseeker", description="TESS development controls only"
    )
    parser.add_argument("--root", type=Path, default=Path("data"))
    sub = parser.add_subparsers(dest="action", required=True)
    for name in (
        "migrate",
        "status",
        "pause",
        "resume",
        "verify",
        "dashboard",
        "files",
    ):
        sub.add_parser(name)
    for name in ("validate", "worker", "drain"):
        p = sub.add_parser(name)
        p.add_argument("--reserve-mb", type=int, default=1024)
        p.add_argument("--memory-percent", type=int, default=95)
        p.add_argument("--tries", type=int, default=4)
        if name == "worker":
            p.add_argument("--poll", type=int, default=15)
            p.add_argument("--backup-dir", type=Path)
            p.add_argument(
                "--sync-hours",
                type=int,
                choices=range(0, 169),
                metavar="0..168",
                default=24,
            )
            p.add_argument(
                "--snapshot-cap",
                type=int,
                choices=range(1, 366),
                metavar="1..365",
                default=14,
            )
    sub.add_parser("export").add_argument("destination", type=Path)
    sub.add_parser("backup").add_argument("destination", type=Path)
    sub.add_parser("restore").add_argument("snapshot", type=Path)
    sub.add_parser("retry").add_argument("job")
    args = parser.parse_args()
    action = args.action
    if action == "restore":
        from .backup import restore

        print(restore(args.snapshot, args.root))
        return
    s = Store(args.root)
    if action == "migrate":
        print(s.path)
    elif action == "status":
        from .api import status

        print(json.dumps(status(s), indent=2))
    elif action == "files":
        with s.db() as db:
            for r in db.execute(
                "SELECT tic,stage,digest FROM jobs WHERE state='completed' ORDER BY created"
            ):
                print(r["tic"], r["stage"], s.artifact(r["digest"]))
    elif action == "verify":
        bad = s.verify()
        print(json.dumps(dict(invalid=bad)))
        return int(bool(bad))
    elif action in ("pause", "resume"):
        s.set("pause", "1" if action == "pause" else "0")
        s.event(action, "cli")
    elif action == "retry":
        s.retry(args.job)
    elif action == "export":
        from .export import export

        for path in export(s, args.destination):
            print(path)
    elif action == "backup":
        from .backup import backup

        print(backup(s, args.destination))
    elif action == "dashboard":
        import uvicorn

        from .api import create_app

        uvicorn.run(
            create_app(s),
            host="127.0.0.1",
            port=8765,
            proxy_headers=False,
            access_log=False,
        )
    else:
        from .pipeline import CONTROLS, schedule
        from .worker import run

        poll = getattr(args, "poll", 15)
        if not (
            args.reserve_mb >= 100
            and 1 <= args.memory_percent <= 100
            and 1 <= args.tries <= 10
            and 1 <= poll <= 60
        ):
            parser.error(
                "Require reserve >=100 MiB, memory 1–100%, tries 1–10, poll 1–60s"
            )
        stop = threading.Event()
        for signum in (signal.SIGINT, signal.SIGTERM):
            signal.signal(signum, lambda *_: stop.set())
        if action == "validate":
            for tic in CONTROLS:
                schedule(s, int(tic), [2])
            schedule(s, 100100827, [2, 3])
        code = run(
            s,
            stop,
            continuous=action == "worker",
            poll=poll,
            reserve_mb=args.reserve_mb,
            memory_percent=args.memory_percent,
            tries=args.tries,
            backup_dir=getattr(args, "backup_dir", None),
            sync_hours=getattr(args, "sync_hours", 24),
            snapshot_cap=getattr(args, "snapshot_cap", 14),
        )
        if action == "validate":
            with s.db() as db:
                if db.execute(
                    "SELECT count(*) FROM jobs WHERE state!='completed'"
                ).fetchone()[0]:
                    return 1
        return code


if __name__ == "__main__":
    raise SystemExit(main())
