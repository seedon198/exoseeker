"""Build a private, portable copy of a verified snapshot, code and offline experiments."""

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path

from exoseeker.backup import check_snapshot
from exoseeker.store import encode, sha, sync_dir

ROOT = Path(__file__).resolve().parents[1]
SUPPLEMENTS = (
    "blind",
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
    "prospective",
    "returns",
    "returns_fit",
    "returns_tls",
    "single",
    "tls",
    "instrumental",
    "variable",
)
LIMIT = 512 * 2**20
V1 = "exoseeker.local-recovery.v1"
V2 = "exoseeker.local-recovery.v2"
OBJECT_ID = re.compile(r"[a-f0-9]{40}(?:[a-f0-9]{24})?")
STUDY_SOURCES = {
    "calibration/design.json": "experiments/calibration/design.json",
    "calibration/run.py": "experiments/calibration/run.py",
    "paired_trials.py": "experiments/paired_trials.py",
    "injection_recovery.py": "experiments/injection_recovery.py",
    "mask_comparison.py": "experiments/mask_comparison.py",
    "science.py": "src/exoseeker/science.py",
    "controls.json": "src/exoseeker/controls.json",
    "paired_trials.json": "config/paired_trials.json",
}


def git(*args):
    return subprocess.check_output(
        ["git", "--no-replace-objects", *args], cwd=ROOT, timeout=60, text=True
    ).strip()


def _blob(revision, name):
    """Read pinned files as bytes. Do not run scripts in an archived checkout."""
    return subprocess.check_output(
        ["git", "--no-replace-objects", "cat-file", "blob", revision + ":" + name],
        cwd=ROOT,
        timeout=20,
    )


def _calibration(folder, revision):
    """Compare the latest mirrored calibration recipe with its bundled sources."""
    path = (folder / "snapshot/state.sqlite").resolve()
    with closing(sqlite3.connect(path.as_uri() + "?immutable=1", uri=True)) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] < 8:
            return None
        row = db.execute("""SELECT f.recipe,f.payload FROM calibration_files f
            JOIN calibration_log l ON f.recipe=l.recipe
            WHERE f.slot=-4 ORDER BY l.id DESC LIMIT 1""").fetchone()
    if not row:
        return None
    recipe, payload = row
    # Match experiments/calibration/run.py exactly. Only an ExoSeeker version
    # bump is neutral. Every locked third-party distribution is significant.
    neutral, count = re.subn(
        rb'(?m)^name = "exoseeker"\nversion = "[^"\n]+"$',
        b'name = "exoseeker"\nversion = "project"',
        _blob(revision, "uv.lock"),
    )
    sources = {
        key: hashlib.sha256(_blob(revision, file)).hexdigest()
        for key, file in STUDY_SOURCES.items()
    }
    sources["dependencies_sha256"] = hashlib.sha256(neutral).hexdigest()
    settings = json.loads(payload)
    if (
        count != 1
        or hashlib.sha256(payload).hexdigest() != recipe
        or settings["sources"] != sources
    ):
        raise ValueError("Frozen calibration sources or dependency lock differ")
    for record in settings["inputs"]:
        digest = record["sha256"]
        if (
            not re.fullmatch(r"[a-f0-9]{64}", digest)
            or not (folder / "snapshot/objects" / digest).is_file()
        ):
            raise ValueError("Calibration input absent from snapshot")
    return recipe


def _study_files(revision, files):
    """Check present optional files against the Git revision recorded by the kit."""
    counts = {}
    for study in ("prospective", "returns", "blind"):
        prefix = f"results/{study}/"
        found = {k[len(prefix) :]: v for k, v in files.items() if k.startswith(prefix)}
        if not found:
            continue
        if study == "blind":
            pins = json.loads(_blob(revision, "config/blind_archive.json"))
            if found != pins:
                raise ValueError("Missing or changed primary-shape supplement")
        elif study == "returns":
            pins = {
                p["product"]: p["sha256"]
                for p in json.loads(_blob(revision, "src/exoseeker/returns.json"))
            }
        else:
            pins = json.loads(_blob(revision, "src/exoseeker/system_pins.json"))[study]
            for name, digest in pins.items():
                if (
                    name.startswith("config/")
                    and hashlib.sha256(_blob(revision, name)).hexdigest() != digest
                ):
                    raise ValueError("Prospective protocol differs from frozen study")
        if any(pins.get(name) != digest for name, digest in found.items()):
            raise ValueError(f"Unrecognized or changed {study} supplement")
        counts[study] = dict(
            included=len(found),
            expected=sum(not k.startswith("config/") for k in pins),
        )
    return counts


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


def _resolve_worker(value, revision):
    """Only a supplied commit ID can select a historical worker."""
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{7,64}", value):
        raise ValueError("Supply a worker commit ID")
    try:
        commit = git("rev-parse", "--verify", value + "^{commit}")
        if not OBJECT_ID.fullmatch(commit) or not commit.startswith(value):
            raise ValueError("Supply a worker commit ID")
        git("merge-base", "--is-ancestor", commit, revision)
    except subprocess.CalledProcessError as exc:
        raise ValueError("Worker must be a known ancestor of HEAD") from exc
    return commit


def _bundled_worker(bundle, revision, worker):
    """Prove ancestry using only the captured history, even on the build host."""
    if not isinstance(worker, str) or not OBJECT_ID.fullmatch(worker):
        raise ValueError("Bad worker revision")
    fmt = "sha256" if len(revision) == 64 else "sha1"
    with tempfile.TemporaryDirectory() as repo:
        try:
            git("init", "--quiet", "--bare", "--object-format=" + fmt, repo)
            git("-C", repo, "bundle", "unbundle", bundle.resolve())
            if git("-C", repo, "cat-file", "-t", worker) != "commit":
                raise ValueError("Expected a worker commit")
            git("-C", repo, "merge-base", "--is-ancestor", worker, revision)
        except subprocess.CalledProcessError as exc:
            raise ValueError(
                "Worker must be an ancestor in the bundled history"
            ) from exc
    return worker


def _worker_sources(revision, sources):
    aliases = source_aliases(sources)
    tree = git("ls-tree", "-z", "--name-only", revision + ":src/exoseeker")
    expected = {name for name in tree.split("\0") if name.endswith(".py")}
    if not expected or sources.keys() - aliases.keys() != expected:
        raise ValueError("Worker Python inventory differs from snapshot")
    for name in sorted(expected):
        raw = _blob(revision, "src/exoseeker/" + name)
        if hashlib.sha256(raw).hexdigest() != sources[name]:
            raise ValueError("Worker differs from snapshot Python source " + name)
    return aliases


def verify(folder):
    files = inventory(folder)
    index = files.pop("RECOVERY.json")
    if index.stat().st_size > 2097152:
        raise ValueError("Unexpected manifest size")
    manifest = json.loads(index.read_bytes())
    if not OBJECT_ID.fullmatch(manifest["revision"]):
        raise ValueError("Bad revision")
    if manifest["schema"] not in (V1, V2):
        raise ValueError("Unknown kit format")
    if {name: sha(path) for name, path in files.items()} != manifest["files"]:
        raise ValueError("Kit contents changed")
    snap = check_snapshot(folder / "snapshot")
    if (
        git("bundle", "list-heads", folder / "code.bundle", "HEAD")
        != manifest["revision"] + " HEAD"
    ):
        raise ValueError("Revision mismatch")
    worker = manifest["revision"]
    if manifest["schema"] == V2:
        worker = _bundled_worker(
            folder / "code.bundle",
            manifest["revision"],
            manifest.get("worker_revision"),
        )
    elif "worker_revision" in manifest:
        raise ValueError("Unexpected worker revision in v1 kit")
    aliases = _worker_sources(worker, snap["environment"]["source"])
    return dict(
        duplicate_files=aliases,
        calibration_recipe=_calibration(folder, manifest["revision"]),
        supplements=_study_files(manifest["revision"], manifest["files"]),
        revision=manifest["revision"],
        worker_revision=worker,
        files=len(files),
        manifest_sha256=sha(folder / "RECOVERY.json"),
    )


def transient(name, path):
    """Omit transfer locks. A leading-dot file has an empty Path.suffix."""
    return (
        path.name == ".DS_Store"
        or path.suffix == ".lock"
        or (name == "returns_tls" and path.name == ".lock" and path.stat().st_size == 0)
    )


def build(snapshot, destination, *, worker_revision=None):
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
    worker = (
        revision
        if worker_revision is None
        else _resolve_worker(worker_revision, revision)
    )
    paths = {"snapshot/" + n: p for n, p in inventory(snapshot).items()}
    snap = check_snapshot(snapshot)
    _worker_sources(worker, snap["environment"]["source"])
    for name in SUPPLEMENTS:
        src = ROOT / "results" / name
        if src.is_symlink():
            raise ValueError("Unexpected study link")
        if name == "blind" and src.exists():
            # Include only the frozen experiment, not the unused metadata drafts.
            pins = json.loads(_blob(revision, "config/blind_archive.json"))
            original = inventory(src)
            for rel, digest in pins.items():
                if rel not in original or sha(original[rel]) != digest:
                    raise ValueError("Missing or changed primary-shape supplement")
                paths["results/blind/" + rel] = original[rel]
            continue
        for rel, path in inventory(src).items():
            if transient(name, path):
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
            schema=V1,
            revision=revision,
            snapshot=snapshot.name,
            files={k: sha(v) for k, v in inventory(stage).items()},
        )
        if worker_revision is not None:
            manifest.update(schema=V2, worker_revision=worker)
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
    parser.add_argument(
        "--worker-revision",
        help="With --snapshot, explicitly match the worker to a Git ancestor by commit ID.",
    )
    args = parser.parse_args()
    if args.worker_revision is not None and not args.snapshot:
        parser.error("--worker-revision requires --snapshot")
    print(
        encode(
            build(args.snapshot, args.kit, worker_revision=args.worker_revision)
            if args.snapshot
            else verify(args.kit.resolve())
        )
    )
