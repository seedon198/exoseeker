"""Verified snapshots for trusted local storage. Never replace a live store."""

import json
import os
import shutil
import sqlite3
import tempfile
import time
import uuid
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from . import evidence
from .store import Store, encode, environment, invalid_evidence, sha, sync_dir


def required_digests(db):
    keys = {
        r[0]
        for r in db.execute("SELECT DISTINCT digest FROM jobs WHERE digest IS NOT NULL")
    }
    if db.execute("PRAGMA user_version").fetchone()[0] >= 5:
        for digest, name, size in db.execute(
            "SELECT digest,product,bytes FROM source_assets"
        ):
            if (digest, name, size) != (
                evidence.PIXEL_SHA256,
                evidence.PIXEL_PRODUCT,
                evidence.PIXEL_BYTES,
            ):
                raise ValueError("Unpinned pixel asset")
            keys.add(digest)
    if db.execute("PRAGMA user_version").fetchone()[0] >= 7:
        keys.update(
            r[0] for r in db.execute("SELECT DISTINCT digest FROM validation_files")
        )
    return keys


def check_snapshot(root):
    index = json.loads((root / "manifest.json").read_text())
    dbfile = root / "state.sqlite"
    if sha(dbfile) != index["database"]:
        raise ValueError("Snapshot database checksum failed")
    with closing(sqlite3.connect(dbfile.as_uri() + "?immutable=1", uri=True)) as db:
        if (
            db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Invalid snapshot database")
        if invalid_evidence(db):
            raise ValueError("Invalid snapshot research attachment")
        expected = required_digests(db)
    if set(index["objects"]) != expected:
        raise ValueError("Incomplete snapshot")
    for key in expected:
        if (
            len(key) != 64
            or any(c not in "0123456789abcdef" for c in key)
            or sha(root / "objects" / key) != key
        ):
            raise ValueError("Invalid snapshot artifact")
    return index


def finish(temp, destination):
    for p in temp.rglob("*"):
        if p.is_file():
            with p.open("rb") as f:
                os.fsync(f.fileno())
    sync_dir(temp / "objects")
    sync_dir(temp)
    if destination.exists():
        raise FileExistsError(destination)
    temp.rename(destination)
    sync_dir(destination.parent)


def backup(store, directory, *, record=True):
    parent = Path(directory).resolve()
    if parent == store.root or store.root in parent.parents:
        raise ValueError("Keep backups outside live data")
    parent.mkdir(parents=True, exist_ok=True)
    dest = parent / (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
    )
    with tempfile.TemporaryDirectory(dir=parent) as name:
        temp = Path(name)
        (temp / "objects").mkdir()
        target = temp / "state.sqlite"
        with store.db() as source, closing(sqlite3.connect(target)) as snapshot:
            source.backup(snapshot)
            snapshot.execute("PRAGMA journal_mode=DELETE")
            keys = sorted(required_digests(snapshot))
        for key in keys:
            shutil.copyfile(store.artifact(key), temp / "objects" / key)
        (temp / "manifest.json").write_text(
            encode(
                dict(
                    database=sha(target),
                    objects=keys,
                    environment=json.loads(environment()),
                )
            )
        )
        check_snapshot(temp)
        finish(temp, dest)
    if record:
        store.event("backup", str(dest))
        store.set("last_backup", str(time.time()))
    return dest


def restore(source, destination):
    dest = Path(destination).resolve()
    if dest.exists():
        raise FileExistsError("Restore requires an unused directory")
    original = Path(source).resolve()
    index = check_snapshot(original)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as name:
        temp = Path(name)
        (temp / "objects").mkdir()
        for f in ["manifest.json", "state.sqlite"]:
            shutil.copyfile(original / f, temp / f)
        for key in index["objects"]:
            shutil.copyfile(original / "objects" / key, temp / "objects" / key)
        check_snapshot(temp)
        restored = Store(temp)
        with restored.db(True) as db:
            db.execute("UPDATE jobs SET expires=0 WHERE state='running'")
            db.execute(
                "DELETE FROM settings WHERE key IN ('heartbeat','status','worker_pid','backup_attempt','backup_success','backup_retry','backup_failures','backup_count','backup_cap','backup_request','study_state','study_child')"
            )
            has_pixels = db.execute("SELECT 1 FROM source_assets LIMIT 1").fetchone()
        if has_pixels:
            pixels = restored.root / "pixels"
            pixels.mkdir(exist_ok=True)
            evidence.copy_pixel_file(
                restored.artifact(evidence.PIXEL_SHA256),
                pixels / evidence.PIXEL_PRODUCT,
            )
        restored.event("restored", str(original))
        finish(temp, dest)
    return dest


def schedule_status(settings):
    last = float(settings.get("backup_success", 0))
    request = float(settings.get("backup_request", 0))
    retry = float(settings.get("backup_retry", 0))
    return dict(
        cap=int(settings.get("backup_cap", 0)),
        count=int(settings.get("backup_count", 0)),
        requested=request or None,
        pending=request > last,
        failures=int(settings.get("backup_failures", 0)),
        retry=retry or None,
        success=last or None,
    )


def request_backup(store):
    """Coalesce duplicate dashboard requests. Only the worker can select a directory."""
    with store.db(True) as db:
        settings = dict(db.execute("SELECT key,value FROM settings"))
        state = schedule_status(settings)
        now = time.time()
        if (
            not state["cap"]
            or not settings.get("worker_pid")
            or now - float(settings.get("heartbeat", 0)) >= 120
        ):
            raise ValueError("No supervised backup worker")
        if state["pending"]:
            return state
        if state["count"] >= state["cap"]:
            raise ValueError("Snapshot cap reached")
        db.execute(
            "INSERT OR REPLACE INTO settings VALUES('backup_request',?)", (str(now),)
        )
        db.execute(
            "INSERT INTO events(time,action,detail) VALUES(?,?,?)",
            (now, "backup requested", "dashboard"),
        )
        return dict(state, pending=True, requested=now)
