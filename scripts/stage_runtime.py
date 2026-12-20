"""Prepare a separate locked worker and dashboard. Never upgrade a running store."""

import argparse
import hashlib
import io
import json
import os
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HISTORICAL = "3e6ad3dce1d99d1727845cebe85582a4a9af04c68850869868f770b05ca1d81c"
STAGED = "ef3933581c6dc7b5f197aa3662fa4390dd6ba06ec8075dc41ce42876739e0448"


def projection(project, lock, package):
    """Apply the single dependency change resolved by uv and pin the entire result."""
    if (
        hashlib.sha256(lock).hexdigest() != HISTORICAL
        or project.count(b"setuptools<81") != 1
    ):
        raise ValueError(
            "Review the runtime projection after a project dependency change"
        )
    tag = b'[[package]]\nname = "setuptools"'
    start = lock.index(tag)
    end = lock.index(b"\n\n[[package]]", start)
    runtime = (
        lock[:start].replace(
            b'name = "setuptools", specifier = "<81"',
            b'name = "setuptools", specifier = "==84.1.0"',
        )
        + package.rstrip()
        + lock[end:]
    )
    if hashlib.sha256(runtime).hexdigest() != STAGED:
        raise ValueError("Unexpected operational lock")
    return project.replace(b"setuptools<81", b"setuptools==84.1.0"), runtime


def stage(target, offline=False):
    target = Path(target).absolute()
    if target.resolve().is_relative_to(ROOT) or target.is_symlink():
        raise ValueError("Use a new separate directory outside the source checkout")
    if target.exists():
        raise FileExistsError(target)
    rev = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    data = subprocess.check_output(
        [
            "git",
            "archive",
            "--format=tar",
            rev,
            ".python-version",
            "pyproject.toml",
            "uv.lock",
            "src",
            "config",
            "scripts/advisory_check.py",
        ],
        cwd=ROOT,
    )
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as archive:
        if any(not (m.isdir() or m.isfile()) for m in archive):
            raise ValueError("Unexpected link in build inputs")
        target.mkdir(mode=0o700)
        archive.extractall(target, filter="data")
    project, lock = target / "pyproject.toml", target / "uv.lock"
    new_project, new_lock = projection(
        project.read_bytes(),
        lock.read_bytes(),
        (target / "config/runtime-setuptools.toml").read_bytes(),
    )
    project.write_bytes(new_project)
    lock.write_bytes(new_lock)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("PYTHON", "UV_", "PIP_", "VIRTUAL_ENV", "CONDA_"))
    }
    env["UV_PROJECT_ENVIRONMENT"] = str(target / ".venv")
    python = target / ".venv/bin/python"

    def execute(args):
        subprocess.run(args, cwd=target, env=env, check=True)

    opts = ["--offline"] if offline else []
    execute(["uv", "sync", "--locked", "--no-editable", "--no-dev", *opts])
    execute(["uv", "pip", "check", "--python", python])
    execute([python, "scripts/advisory_check.py"])
    record = dict(
        source=rev,
        runtime_lock=STAGED,
        original_lock=HISTORICAL,
        role="Isolated operations rehearsal only. Frozen science uses the historical checkout.",
    )
    with (target / "STAGED.json").open("x") as out:
        json.dump(record, out, indent=2)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    try:
        print(json.dumps(stage(args.target, args.offline)))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
