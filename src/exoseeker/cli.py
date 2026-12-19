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
        "soak",
        "associate",
        "pause",
        "resume",
        "verify",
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
                "--calibration-project",
                type=Path,
                help="Trusted checkout of the fixed offline development trial",
            )
            p.add_argument(
                "--catalog-days",
                type=int,
                choices=range(0, 366),
                metavar="0..365",
                default=7,
            )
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
    start = sub.add_parser(
        "start", help="Start a detached local validation worker and dashboard"
    )
    start.add_argument("--port", type=int, default=8765)
    start.add_argument("--backup-dir", type=Path)
    start.add_argument(
        "--no-sync",
        action="store_true",
        help="Disable scheduled CAOM and catalog requests",
    )
    sub.add_parser(
        "stop",
        help="Gracefully stop only the pair started by this store's start command",
    )
    sub.add_parser("dashboard").add_argument("--port", type=int, default=8765)
    sub.add_parser("catalogs")
    sub.add_parser(
        "calibration-export", help="Rebuild calibration files on a fresh path"
    ).add_argument("destination", type=Path)
    sub.add_parser(
        "calibration-retry", help="Release an inspected calibration quarantine"
    )
    record = sub.add_parser(
        "attach-validation",
        help="Archive a completed validation study without creating signals",
    )
    record.add_argument(
        "study", choices=["paired", "pilot", "multi", "single", "prospective"]
    )
    record.add_argument("--results", type=Path, default=Path("results"))
    record.add_argument("--config", type=Path, default=Path("config"))
    sub.add_parser("attach-pixels").add_argument("files", nargs="+", type=Path)
    sub.add_parser("attach-gaia").add_argument("files", nargs="+", type=Path)
    sub.add_parser("attach-fit").add_argument("files", nargs="+", type=Path)
    sub.add_parser("attach-tls").add_argument("files", nargs="+", type=Path)
    sub.add_parser("export").add_argument("destination", type=Path)
    sub.add_parser("backup").add_argument("destination", type=Path)
    sub.add_parser("restore").add_argument("snapshot", type=Path)
    sub.add_parser("retry").add_argument("job")
    campaign = sub.add_parser(
        "campaign", help="Manage scoped development controls"
    ).add_subparsers(dest="operation", required=True)
    for option in ("register", "check"):
        campaign.add_parser(option).add_argument("file", type=Path)
    campaign.add_parser("seed").add_argument("folder", type=Path)
    campaign.add_parser("list")
    for option in ("pause", "resume", "retire"):
        cmd = campaign.add_parser(option)
        cmd.add_argument("key")
        cmd.add_argument("--revision", type=int, required=True)
        cmd.add_argument("--reason", required=True)
        if option == "retire":
            cmd.add_argument("--confirm-retire", action="store_true", required=True)
    args = parser.parse_args()
    action = args.action
    if action == "restore":
        from .backup import restore

        print(restore(args.snapshot, args.root))
        return
    s = Store(args.root)
    if action == "campaign":
        from . import campaigns

        try:
            if args.operation == "check":
                result = campaigns.freeze(campaigns.read_plan(args.file))
            elif args.operation == "register":
                result = campaigns.register(s, campaigns.read_plan(args.file))
            elif args.operation == "seed":
                result = {"verified": campaigns.seed(s, args.folder)}
            elif args.operation == "list":
                with s.db() as db:
                    result = campaigns.summary(db)
            else:
                result = campaigns.transition(
                    s, args.key, args.operation, args.reason, args.revision
                )
            print(json.dumps(result, indent=2))
        except (ValueError, OSError, KeyError) as exc:
            parser.error(str(exc))
    elif action in ("start", "stop"):
        from .local import manage

        try:
            print(
                json.dumps(
                    manage(
                        s,
                        action,
                        getattr(args, "port", 8765),
                        getattr(args, "backup_dir", None),
                        getattr(args, "no_sync", False),
                    )
                )
            )
        except (ValueError, RuntimeError, TimeoutError) as exc:
            parser.error(str(exc))
    elif action == "migrate":
        print(s.path)
    elif action == "status":
        from .api import status

        print(json.dumps(status(s), indent=2))
    elif action == "calibration-export":
        from .calibration_store import restore_files

        if args.destination.exists():
            parser.error("Use an unused output directory")
        report = restore_files(s, args.destination)
        print(json.dumps(report))
    elif action == "calibration-retry":
        if int(s.setting("study_failures", "0")) < 4:
            parser.error("There is no quarantined study")
        s.set("study_due", "0")
        s.set("study_failures", "0")
        s.event("calibration retry", "cli")
    elif action == "soak":
        from .monitor import summary

        with s.db() as db:
            print(json.dumps(summary(db), indent=2))
    elif action == "associate":
        from .associations import sync

        print(json.dumps(sync(s)))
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
    elif action == "attach-validation":
        from .validation import attach

        print(json.dumps(attach(s, args.study, args.results / args.study, args.config)))
    elif action == "catalogs":
        from .catalogs import refresh

        result = refresh(s)
        print(json.dumps(result, indent=2))
        return int(bool(result["errors"]))
    elif action in ("attach-gaia", "attach-tls", "attach-fit", "attach-pixels"):
        from .evidence import ingest_fit, ingest_gaia, ingest_pixels, ingest_tls

        ingest = {
            "attach-tls": ingest_tls,
            "attach-gaia": ingest_gaia,
            "attach-fit": ingest_fit,
            "attach-pixels": ingest_pixels,
        }[action]
        for path in args.files:
            print(json.dumps(ingest(s, path)))
        if action == "attach-tls":
            from .associations import sync

            sync(s)
    elif action == "dashboard":
        if not 1024 <= args.port <= 65535:
            parser.error("Use a port between 1024 and 65535")
        import uvicorn

        from .api import create_app

        uvicorn.run(
            create_app(s),
            host="127.0.0.1",
            port=args.port,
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
            catalog_days=getattr(args, "catalog_days", 7),
            calibration_project=getattr(args, "calibration_project", None),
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
