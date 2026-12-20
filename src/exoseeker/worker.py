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

from . import campaigns, monitor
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
        missing = db.execute("""SELECT 1 FROM runs r JOIN jobs j ON r.id=j.id WHERE j.state='completed'
            AND NOT EXISTS(SELECT 1 FROM catalog_checks c WHERE c.run=r.id) LIMIT 1""").fetchone()
        from .followup import catalog_pending

        pending = catalog_pending(db)
    previous = max(last, float(store.setting("catalog_attempt", "0")))
    if pending and has_reports and now >= previous + 3600:
        return True
    if missing and now >= previous + 300:
        return True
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


def scheduled_backup(store, directory, cap, now, reserve_mb):
    """Only success resets the daily timer. Back off after failure or interruption."""
    from .backup import backup

    last = float(store.setting("backup_success", "0"))
    finished = float(store.setting("study_finished", "0"))
    request = float(store.setting("backup_request", "0"))
    if now - last < 86400 and max(finished, request) <= last:
        return True
    if now < float(store.setting("backup_retry", "0")):
        return True
    failures = int(store.setting("backup_failures", "0"))
    store.set("backup_attempt", str(now))
    store.set("backup_retry", str(now + 300))
    try:
        count = sum(1 for _ in directory.glob("*/manifest.json"))
        store.set("backup_count", str(count))
        if count >= cap:
            raise RuntimeError(
                "Snapshot cap reached. Archive verified backups before resuming."
            )
        directory.mkdir(parents=True, exist_ok=True)
        with store.db() as db:
            from .backup import required_digests

            size = sum(store.artifact(k).stat().st_size for k in required_digests(db))
            size += (
                db.execute("PRAGMA page_count").fetchone()[0]
                * db.execute("PRAGMA page_size").fetchone()[0]
            )
        if shutil.disk_usage(directory).free < size + reserve_mb * 2**20:
            raise OSError("Backup would violate disk reserve")
        backup(store, directory)
    except Exception as exc:
        failures += 1
        wait = min(3600, 300 * 2 ** min(4, failures - 1))
        store.set("backup_failures", str(failures))
        store.set("backup_retry", str(now + wait))
        store.event("backup failure", str(exc)[:300])
        return False
    with store.db(True) as db:
        db.executemany(
            "INSERT OR REPLACE INTO settings VALUES(?,?)",
            [
                ("backup_failures", "0"),
                ("backup_retry", "0"),
                ("backup_success", str(now)),
                ("backup_count", str(count + 1)),
            ],
        )
    return True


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
    store.set("backup_cap", str(snapshot_cap if backup_dir else 0))
    if backup_dir:
        store.set(
            "backup_count", str(sum(1 for _ in backup_dir.glob("*/manifest.json")))
        )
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
                if backup_dir and not scheduled_backup(
                    store, backup_dir, snapshot_cap, now, reserve_mb
                ):
                    failed = True
                try:
                    deferred, advanced = campaigns.tick(
                        store, continuous and bool(sync_hours)
                    )
                except (ValueError, KeyError, TypeError, OSError) as exc:
                    # Block campaign claims on a scheduler fault, leave legacy jobs eligible.
                    with store.db() as db:
                        deferred = {
                            row[0]: "scheduler fault"
                            for row in db.execute("SELECT id FROM campaigns")
                        }
                    if now - float(store.setting("campaign_error_at", "0")) > 300:
                        store.event("campaign scheduler error", str(exc)[:200])
                        store.set("campaign_error_at", str(now))
                    advanced = False
                job = store.claim(deferred)
                if not job and advanced:
                    if continuous:
                        stop.wait(2)
                    continue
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
