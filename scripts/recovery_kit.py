"""Build a private, portable copy of a verified snapshot, code and offline experiments."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from exoseeker.backup import check_snapshot
from exoseeker.store import encode, sha, sync_dir

ROOT = Path(__file__).resolve().parents[1]
SUPPLEMENTS = (
    "detrending",
    "fits",
    "gaia",
    "injections",
    "mask-comparison",
    "multi",
    "paired",
    "pilot",
    "pilot_diagnostics",
    "pixels",
    "single",
    "tls",
    "instrumental",
    "variable",
)
LIMIT = 512 * 2**20


def git(*args):
    return subprocess.check_output(
        ["git", *args], cwd=ROOT, timeout=60, text=True
    ).strip()


def inventory(directory):
    total = 0
    paths = {}
    for item in sorted(directory.rglob("*")):
        if item.is_symlink():
            raise ValueError("Refusing symlink in recovery inputs")
        if item.is_dir():
            continue
        if not item.is_file():
            raise ValueError("Unexpected entry")
        total += item.stat().st_size
        if total > LIMIT or len(paths) >= 4096:
            raise ValueError("Recovery kit exceeds the local validation budget")
        paths[item.relative_to(directory).as_posix()] = item
    return paths


def source_aliases(sources):
    """Account for identical numbered filesystem copies without trusting extra code."""
    aliases = {}
    for name, digest in sources.items():
        if re.fullmatch(r"[a-zA-Z0-9_]+[.]py", name):
            continue
        match = re.fullmatch(r"([A-Za-z0-9_]+) [1-9][0-9]*[.]py", name)
        if not match or sources.get(match[1] + ".py") != digest:
            raise ValueError("Unknown source or divergent copy")
        aliases[name] = match[1] + ".py"
    return aliases


def verify(folder):
    files = inventory(folder)
    index = files.pop("RECOVERY.json")
    if index.stat().st_size > 2097152:
        raise ValueError("Unexpected manifest size")
    manifest = json.loads(index.read_bytes())
    if not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", manifest["revision"]):
        raise ValueError("Bad revision")
    if manifest["schema"] != "exoseeker.local-recovery.v1":
        raise ValueError("Unknown kit format")
    if {name: sha(path) for name, path in files.items()} != manifest["files"]:
        raise ValueError("Kit contents changed")
    snap = check_snapshot(folder / "snapshot")
    if (
        git("bundle", "list-heads", folder / "code.bundle", "HEAD")
        != manifest["revision"] + " HEAD"
    ):
        raise ValueError("Revision mismatch")
    aliases = source_aliases(snap["environment"]["source"])
    for name, digest in snap["environment"]["source"].items():
        if name in aliases:
            continue
        raw = subprocess.check_output(
            [
                "git",
                "cat-file",
                "blob",
                manifest["revision"] + ":src/exoseeker/" + name,
            ],
            cwd=ROOT,
            timeout=20,
        )
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("Checkout differs from snapshot Python source")
    return dict(
        duplicate_files=aliases,
        revision=manifest["revision"],
        files=len(files),
        manifest_sha256=sha(folder / "RECOVERY.json"),
    )


def build(snapshot, destination):
    snapshot = snapshot.resolve()
    destination = destination.resolve()
    if (
        destination.exists()
        or destination.is_relative_to(snapshot)
        or destination.is_relative_to(ROOT)
        and not destination.is_relative_to(ROOT / "backups")
    ):
        raise ValueError("Use a fresh destination outside managed data")
    revision = git("rev-parse", "HEAD")
    if git(
        "status",
        "--porcelain",
        "--",
        "config",
        "src",
        "experiments",
        "scripts",
        "uv.lock",
        "pyproject.toml",
    ):
        raise ValueError(
            "Commit implementation and study configuration before packaging"
        )
    paths = {"snapshot/" + n: p for n, p in inventory(snapshot).items()}
    check_snapshot(snapshot)
    for name in SUPPLEMENTS:
        src = ROOT / "results" / name
        if src.is_symlink():
            raise ValueError("Unexpected study link")
        for rel, path in inventory(src).items():
            if path.name == ".DS_Store" or path.suffix == ".lock":
                continue
            if path.suffix not in {
                ".csv",
                ".url",
                ".json",
                ".fits",
                ".png",
                ".sha256",
                ".summary",
                ".zip",
                ".md",
            }:
                raise ValueError("Review unexpected supplemental file " + rel)
            paths["results/" + name + "/" + rel] = path
    destination.parent.mkdir(parents=True, exist_ok=True)
    if (
        shutil.disk_usage(destination.parent).free < LIMIT + 2**30
        or sum(p.stat().st_size for p in paths.values()) > LIMIT
    ):
        raise OSError("Insufficient budget for validation kit")
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        stage = Path(temp)
        git("bundle", "create", stage / "code.bundle", "HEAD")
        git("bundle", "verify", stage / "code.bundle")
        for rel, path in paths.items():
            dst = stage / rel
            dst.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(path, dst)
            if sha(dst) != sha(path):
                raise ValueError("Supplement changed during capture")
        manifest = dict(
            schema="exoseeker.local-recovery.v1",
            revision=revision,
            snapshot=snapshot.name,
            files={k: sha(v) for k, v in inventory(stage).items()},
        )
        (stage / "RECOVERY.json").write_text(encode(manifest))
        result = verify(stage)
        for f in inventory(stage).values():
            with f.open("rb") as stream:
                os.fsync(stream.fileno())
        for path in sorted(stage.rglob("*"), reverse=True):
            if path.is_dir():
                sync_dir(path)
        sync_dir(stage)
        if destination.exists():
            raise FileExistsError(destination)
        stage.rename(destination)
        sync_dir(destination.parent)
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    parser.add_argument(
        "--snapshot",
        type=Path,
        help="Build instead of checking. Use a trusted private snapshot.",
    )
    args = parser.parse_args()
    print(
        encode(
            build(args.snapshot, args.kit)
            if args.snapshot
            else verify(args.kit.resolve())
        )
    )
