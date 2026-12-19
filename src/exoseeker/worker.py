import fcntl
import json
import logging
import os
import shutil
import threading
import time
import uuid
from contextlib import contextmanager
from logging.handlers import RotatingFileHandler

import psutil

from . import monitor
from .pipeline import execute
from .store import LEASE, encode


def logging_setup(store):
    log = logging.getLogger("exoseeker")
    log.setLevel(logging.INFO)
    if not log.handlers:
        log.addHandler(
            RotatingFileHandler(
                store.root / "worker.log", maxBytes=2_000_000, backupCount=3
            )
        )
    return log


def throttle(store, reserve_mb=1024, memory_percent=95):
    if shutil.disk_usage(store.root).free < reserve_mb * 2**20:
        return "disk reserve"
    if psutil.virtual_memory().percent >= memory_percent:
        return "memory pressure"
    return ""


def heartbeat(store, owner, done):
    while not done.wait(LEASE / 3):
        if not store.renew(owner):
            break
        store.set("heartbeat", str(time.time()))


def step(store, job, log, tries=4):
    temp = store.objects / (job["owner"] + ".part")
    done = threading.Event()
    keeper = threading.Thread(
        target=heartbeat, args=(store, job["owner"], done), daemon=True
    )
    keeper.start()
    record = dict(job=job["id"], tic=job["tic"], stage=job["stage"])
    keep_partial = False
    try:
        execute(store, job, temp)
        store.publish(job, temp)
        record["outcome"] = "completed"
    except Exception as exc:
        keep_partial = job["stage"] == "download" and isinstance(exc, OSError)
        record["error"] = store.fail(
            job, exc, isinstance(exc, (ValueError, KeyError)), tries
        )
    finally:
        done.set()
        keeper.join()
        if not keep_partial:
            temp.unlink(missing_ok=True)
    log.info(encode(dict(time=time.time(), **record)))
    return record


@contextmanager
def worker_lock(store):
    # One scheduler per local store. The OS releases the lock even on SIGKILL.
    with (store.root / "worker.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("A worker is already active for this store") from exc
        yield


def catalog_due(store, now, days):
    if not days:
        return False
    with store.db() as db:
        last = db.execute("SELECT max(checked) FROM catalog_checks").fetchone()[0] or 0
        has_reports = db.execute(
            "SELECT 1 FROM jobs WHERE stage='report' AND state='completed' LIMIT 1"
        ).fetchone()
    previous = max(last, float(store.setting("catalog_attempt", "0")))
    return bool(has_reports) and now >= previous + days * 86400


def index_signals(store):
    """A faulty extra record must not cause completed jobs to be retried."""
    from .associations import sync

    try:
        return sync(store)
    except (KeyError, ValueError, TypeError, OSError) as exc:
        store.event("association check failed", str(exc)[:250])
        return None


def run(store, stop, **options):
    with worker_lock(store):
        return work_loop(store, stop, **options)


def work_loop(
    store,
    stop,
    continuous=False,
    poll=15,
    reserve_mb=1024,
    memory_percent=95,
    tries=4,
    backup_dir=None,
    sync_hours=24,
    snapshot_cap=14,
    catalog_days=7,
    calibration_project=None,
):
    log = logging_setup(store)
    instance = uuid.uuid4().hex
    if continuous:
        monitor.audit(store, time.time(), force=True)
    else:
        store.verify(repair=True)
    index_signals(store)
    study = None
    if continuous and calibration_project:
        from .experiment import Calibration

        try:
            study = Calibration(store, calibration_project)
        except (OSError, ValueError, KeyError) as exc:
            store.set("study_state", "invalid configuration")
            store.event("calibration setup failure", str(exc)[:200])
    elif continuous:
        store.set("study_state", "not enabled")
    store.set("worker_pid", str(os.getpid()))
    store.event("worker started", "continuous" if continuous else "drain")
    failed = False
    try:
        while not stop.is_set():
            now = time.time()
            store.set("heartbeat", str(now))
            reason = throttle(store, reserve_mb, memory_percent)
            if store.setting("pause") == "1":
                reason = "paused"
            store.set("status", reason or "available")
            if continuous:
                monitor.sample(store, instance, reason or "available", now)
            if study:
                study.tick(reason, now)
            if not reason:
                if continuous:
                    monitor.audit(store, now)
                if backup_dir and (
                    now - float(store.setting("backup_attempt", "0")) >= 86400
                    or float(store.setting("study_finished", "0"))
                    > float(store.setting("backup_attempt", "0"))
                ):
                    from .backup import backup

                    store.set("backup_attempt", str(now))
                    try:
                        if (
                            sum(1 for _ in backup_dir.glob("*/manifest.json"))
                            >= snapshot_cap
                        ):
                            raise RuntimeError(
                                "Snapshot cap reached. Archive verified backups before resuming."
                            )
                        backup(store, backup_dir)
                    except Exception as exc:
                        store.event("backup failure", str(exc)[:300])
                        failed = True
                job = store.claim()
                if job:
                    result = step(store, job, log, tries)
                    if (
                        job["stage"] == "report"
                        and result.get("outcome") == "completed"
                    ):
                        index_signals(store)
                    failed |= "error" in result
                    if not continuous:
                        print(json.dumps(result), flush=True)
                    if job["stage"] == "download":
                        stop.wait(1)
                    continue
                if continuous and sync_hours:
                    from .archive import sync_one

                    if sync_one(store, sync_hours * 3600):
                        stop.wait(2)
                        continue
                    if catalog_due(store, now, catalog_days):
                        from .catalogs import refresh

                        store.set("catalog_attempt", str(now))
                        store.set("status", "catalog refresh")
                        try:
                            refresh(store)
                        except Exception as exc:
                            store.event("catalog failure", str(exc).split("?")[0][:300])
                        continue
            if not continuous:
                if reason:
                    print(reason)
                return int(failed or bool(reason))
            stop.wait(poll)
        return int(failed)
    finally:
        if study:
            study.close()
        store.set("worker_pid", "")
        store.set("status", "stopped")
        store.event("worker stopped", "graceful")
