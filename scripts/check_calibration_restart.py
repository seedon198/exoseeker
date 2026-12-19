"""Kill only an isolated offline supervisor and check adoption of its study process."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from exoseeker import calibration_store as cs
from exoseeker.backup import restore
from exoseeker.experiment import command, previous_writer
from exoseeker.store import Store


def check(source, tmp):
    repo = Path(__file__).resolve().parents[1]
    store = Store(restore(source, tmp / "store"))
    project = tmp / "project"
    for name in (
        "uv.lock",
        "config/paired_trials.json",
        "experiments/calibration/design.json",
        "experiments/calibration/run.py",
        "experiments/paired_trials.py",
        "experiments/injection_recovery.py",
        "experiments/mask_comparison.py",
    ):
        dest = project / name
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(repo / name, dest)
    shutil.copytree(
        repo / "src/exoseeker",
        project / "src/exoseeker",
        ignore=shutil.ignore_patterns("__pycache__"),
    )

    def completed():
        with store.db() as db:
            return (cs.latest(db) or {}).get("completed", 0)

    with store.db() as db:
        if db.execute("SELECT 1 FROM jobs WHERE state!='completed'").fetchone():
            raise ValueError("Use a validation snapshot with an empty queue")
        attempts = db.execute("SELECT count(*) FROM attempts").fetchone()[0]
    start = completed()
    if (
        start >= cs.TOTAL - 10
        or store.setting("pause") == "1"
        or store.setting("study_pause") == "1"
    ):
        raise ValueError(
            "Requires an unpaused snapshot with at least eleven trials remaining"
        )
    child_cmd, env, _ = command(project, store)

    def launch():
        return subprocess.Popen(
            [
                sys.executable,
                "-m",
                "exoseeker.cli",
                "--root",
                str(store.root),
                "worker",
                "--poll",
                "1",
                "--sync-hours",
                "0",
                "--calibration-project",
                str(project),
            ],
            cwd=project,
            env=env,
            start_new_session=True,
        )

    def wait_for_trial(p, n):
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline and p.poll() is None:
            if store.setting("worker_pid") == str(p.pid) and completed() > n:
                return completed()
            time.sleep(0.25)
        raise RuntimeError(
            f"Stalled scratch worker at {completed()} ({store.setting('study_state')})"
        )

    supervisor = launch()
    orphan = None
    try:
        prior = wait_for_trial(supervisor, start)
        orphan = previous_writer(store, project, child_cmd)
        assert orphan is not None
        child = orphan.process.pid
        supervisor.kill()
        supervisor.wait(timeout=10)
        assert orphan.poll() is None
        supervisor = launch()
        after = wait_for_trial(supervisor, prior + 1)
        assert json.loads(store.setting("study_child"))["pid"] == child
        assert orphan.poll() is None
        supervisor.terminate()
        supervisor.wait(timeout=75)
        assert supervisor.returncode == 0 and orphan.poll() is not None
        assert not store.verify()
        with store.db() as db:
            assert db.execute("SELECT count(*) FROM attempts").fetchone()[0] == attempts
            assert db.execute(
                "SELECT count(*) FROM events WHERE action='calibration writer recovered' AND detail=?",
                (str(child),),
            ).fetchone()[0]
        print(
            json.dumps(
                dict(
                    initial=start,
                    before_kill=prior,
                    adopted_at=after,
                    closed=completed(),
                    unchanged_attempts=attempts,
                )
            )
        )
    finally:
        if supervisor.poll() is None:
            supervisor.terminate()
            supervisor.wait(timeout=75)
        for process in [orphan, previous_writer(store, project, child_cmd)]:
            if process and process.poll() is None:
                process.terminate()
                process.wait(timeout=60)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    opts = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Enable assertions")
    with TemporaryDirectory(prefix="isolated-restart-") as directory:
        check(opts.snapshot, Path(directory).resolve())
