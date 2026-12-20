"""Verify and file older snapshots under history/. No deletion or disk reclamation."""

import argparse
import fcntl
import json
import os
import re
import sqlite3
from pathlib import Path

from exoseeker.store import sync_dir
from scripts.mirror_backup import _private, inspect_snapshot

NAME = re.compile(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}")


def _check(path, device):
    _private(path, device)
    return inspect_snapshot(path)[0]


def _file(source, target, device, expected):
    if os.path.lexists(target):
        raise FileExistsError(target)
    if _check(source, device) != expected:
        raise ValueError("Snapshot changed after preflight")
    source.rename(target)
    sync_dir(target.parent)
    sync_dir(source.parent)
    if _check(target, device) != expected:
        raise ValueError(f"Archive verification failed at {target}")


def archive(directory, *, keep, apply=False):
    """Each atomic rename retains the original snapshot name and all its bytes."""
    if type(keep) is not int or keep < 2:
        raise ValueError("Keep at least two recent snapshots")
    root = Path(directory).absolute()
    if root != root.resolve(strict=True):
        raise ValueError("Use a direct directory path without symbolic links")
    device = root.stat().st_dev
    _private(root, device)
    fd = os.open(root, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        history = root / "history"
        if os.path.lexists(history):
            _private(history, device)
            if os.path.lexists(history / "manifest.json"):
                raise ValueError("History must not itself be a snapshot")
        records = []
        # Ignore maintenance trees, recovery kits and unpublished temporary copies.
        for path in sorted(root.iterdir()):
            if not NAME.fullmatch(path.name):
                continue
            if os.path.lexists(history / path.name):
                raise FileExistsError(history / path.name)
            records.append(_check(path, device))
        selected = records[:-keep]
        if apply and selected:
            history.mkdir(mode=0o700, exist_ok=True)
            _private(history, device)
            sync_dir(root)
            for record in selected:
                name = record["snapshot"]
                _file(root / name, history / name, device, record)
        return dict(
            action="archived" if apply else "preview",
            directory=str(root),
            destination=str(history),
            verified=len(records),
            selected=selected,
            retained=[record["snapshot"] for record in records[-keep:]],
            independent_copy=False,
        )
    finally:
        os.close(fd)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--keep", type=int, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                archive(args.directory, keep=args.keep, apply=args.apply), indent=2
            )
        )
    except (ValueError, TypeError, KeyError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
