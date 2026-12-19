"""Supervise exactly one bounded, offline paired calibration, explicitly enabled by CLI."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import psutil

from . import calibration_store
from .store import encode, sha

TOTAL = 4638
DEFER = 75


def command(project, store):
    project = Path(project)
    if not project.is_absolute() or project != project.resolve():
        raise ValueError("Use the absolute path of the trusted calibration checkout")
    if (
        sha(project / "config/paired_trials.json")
        != "676b69c4480183fc3d68d76dd164d5523ce0be155668ecd82d64563329166cfa"
    ):
        raise ValueError("Unknown paired design")
    design = json.loads((project / "experiments/calibration/design.json").read_text())
    if (
        design["hosts"] != [100100827, 402026209]
        or design["max_pairs"] != TOTAL
        or design["schema"] != "exoseeker.calibration.v1"
        or design["seed"] != 2026121947
    ):
        raise ValueError("Unapproved validation design")
    out = project / "results/calibration"
    if out.resolve() != out:
        raise ValueError("Unexpected calibration output path")
    env = {
        k: v
        for k, v in os.environ.items()
        if k in ("HOME", "LANG", "LC_ALL", "PATH", "TMPDIR", "TZ")
    }
    env.update(
        OMP_NUM_THREADS="1",
        VECLIB_MAXIMUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        PYTHONPATH=str(project / "src"),
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONUNBUFFERED="1",
        MPLBACKEND="Agg",
    )
    args = [
        "/usr/bin/nice",
        "-n",
        "10",
        sys.executable,
        "-m",
        "experiments.calibration.run",
        "--objects",
        str(store.objects),
        "--output",
        str(out),
        "--steps",
        str(TOTAL),
    ]
    return args, env, out


class RecoveredWriter:
    """Observe an orphan only if its exact original identity and arguments still match."""

    def __init__(self, record, project, args):
        self.project = project
        self.args = args[3:]  # nice replaces itself with Python
        self.process = psutil.Process(record["pid"])
        self.birth = record["birth"]

    def poll(self):
        p = self.process
        try:
            valid = (
                p.is_running()
                and p.status() != psutil.STATUS_ZOMBIE
                and p.create_time() == self.birth
                and p.uids().real == os.getuid()
                and p.cmdline() == self.args
                and Path(p.cwd()) == self.project
            )
        except psutil.Error:
            valid = False
        return None if valid else 0

    def terminate(self):
        if self.poll() is None:
            self.process.terminate()

    def kill(self):
        if self.poll() is None:
            self.process.kill()

    def wait(self, timeout):
        try:
            return self.process.wait(timeout=timeout)
        except psutil.TimeoutExpired as exc:
            raise subprocess.TimeoutExpired(self.args, timeout) from exc


def previous_writer(store, project, args):
    record = store.setting("study_child")
    if record:
        try:
            saved = json.loads(record)
            if type(saved["pid"]) is int and saved["pid"] > 1:
                writer = RecoveredWriter(saved, project, args)
                if writer.poll() is None:
                    return writer
        except (ValueError, KeyError, TypeError, psutil.Error):
            pass
    return None


def register_writer(store, child):
    try:
        birth = psutil.Process(child.pid).create_time()
        store.set("study_child", encode(dict(pid=child.pid, birth=birth)))
    except psutil.NoSuchProcess:
        pass  # The next poll observes its exit code.
    except psutil.Error as exc:
        raise RuntimeError("Cannot record study process identity") from exc


class Calibration:
    def __init__(self, store, project):
        self.store = store
        self.project = Path(project)
        self.args, self.env, self.output = command(project, store)
        self.child = None
        self.last = None
        self.restored = False
        self.state = None
        self.last_progress = time.monotonic()
        self.failures = int(store.setting("study_failures", "0"))
        self.due = float(store.setting("study_due", "0"))
        self.child = previous_writer(store, self.project, self.args)
        if self.child:
            self.restored = True
            self.status("running")
            store.event("calibration writer recovered", str(self.child.process.pid))

    def status(self, state):
        if state != self.state:
            self.store.set("study_state", state)
            self.store.event("calibration", state)
            self.state = state

    def defer(self, reason, resource=False):
        if not resource:
            self.failures += 1
            self.store.set("study_failures", str(self.failures))
        self.due = time.time() + (300 if resource else 60 * 2 ** min(self.failures, 5))
        self.store.set("study_due", str(self.due))
        self.status(reason if self.failures < 4 else "quarantined · " + reason)

    def shutdown(self):
        if self.child and self.child.poll() is None:
            try:
                self.child.terminate()
                try:
                    self.child.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    self.child.kill()
                    self.child.wait(timeout=10)
            except (ProcessLookupError, psutil.NoSuchProcess):
                pass
        if self.child:
            self.store.set("study_child", "")
        self.child = None

    def capture(self):
        if not self.restored:
            self.output.mkdir(parents=True, exist_ok=True)
            if (self.output / "summary.json").exists():
                calibration_store.mirror(self.store, self.output)
            calibration_store.restore_files(self.store, self.output)
            self.restored = True
        d = calibration_store.mirror(self.store, self.output)
        completed = (d or {}).get("completed", 0)
        if self.last != completed:
            if self.last is not None and completed > self.last and self.failures:
                self.failures = 0
                self.store.set("study_failures", "0")
            self.last_progress = time.monotonic()
            self.last = completed
        return completed

    def tick(self, reason, now):
        if self.state == "complete":
            return
        if self.failures >= 4 and self.store.setting("study_failures") == "0":
            self.failures = 0
            self.due = 0
        if self.failures >= 4:
            self.status("quarantined · inspect calibration.log")
            return
        if now < self.due:
            if not self.state:
                self.status("retry pending")
            return
        try:
            if (
                reason
                or (self.output / "PAUSE").exists()
                or self.store.setting("study_pause") == "1"
            ):
                running = self.child is not None
                self.shutdown()
                if running and reason != "disk reserve":
                    self.capture()
                self.status(reason or "paused")
                return
            if self.child:
                code = self.child.poll()
                if code is not None:
                    self.child = None
                    self.store.set("study_child", "")
                    if code != 0:
                        self.defer(f"child exit {code}", resource=code == DEFER)
                        return
            n = self.capture()
            if n == TOTAL:
                if self.child is None:
                    self.status("complete")
                    if not self.store.setting("study_finished"):
                        self.store.set("study_finished", str(now))
                return
            if self.child:
                if time.monotonic() - self.last_progress > 600:
                    self.shutdown()
                    self.defer("no verified progress for ten minutes")
                return
            log = self.store.root / "calibration.log"
            if log.exists() and log.stat().st_size > 2**20:
                os.replace(log, self.store.root / "calibration.log.1")
            with log.open("ab") as stream:
                self.child = subprocess.Popen(
                    self.args,
                    cwd=self.project,
                    stdin=subprocess.DEVNULL,
                    stdout=stream,
                    stderr=subprocess.STDOUT,
                    env=self.env,
                    close_fds=True,
                )
            register_writer(self.store, self.child)
            self.last_progress = time.monotonic()
            self.status("running")
        except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
            self.shutdown()
            self.defer(type(exc).__name__ + " · " + str(exc)[:140])

    def close(self):
        self.shutdown()
        if self.state == "running":
            try:
                self.capture()
            except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
                self.store.event("calibration mirror failure", str(exc)[:150])
            self.status("stopped")


def progress(db, settings):
    try:
        report = calibration_store.latest(db)
    except (ValueError, KeyError, TypeError):
        return dict(state="checksum failure", report=None)
    return dict(
        state=settings.get("study_state", "not enabled"),
        report=report,
        paused=settings.get("study_pause") == "1",
        failures=int(settings.get("study_failures", "0")),
    )
