"""Bounded, atomic files for one preregistered TESS development observation."""

import hashlib
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from exoseeker.store import encode, identity, sha, sync_dir

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/single"
# Frozen after the one authorized transfer, before any detector run.
PRODUCT = "c104ba8140e502711f6cce35a4832045609283d88498fe137e89f0ea5786b8ad"
PROTOCOL = "f61dfe4fcd2beca2d8d707e167385691638ae5076a28cd6188d5e120ed174479"


def read(path, expected=None, limit=2**20):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise ValueError(f"Unexpected file {path.name}")
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    if len(raw) > limit or (expected and hashlib.sha256(raw).hexdigest() != expected):
        raise ValueError(f"Checksum or size failure {path.name}")
    return raw


CFG = json.loads(read(ROOT / "config/single.json", PROTOCOL))


def init():
    if OUTPUT.resolve() != OUTPUT:
        raise ValueError("Unexpected study path")
    OUTPUT.mkdir(parents=True, exist_ok=True, mode=0o700)


def publish(path, raw):
    if path.is_symlink() or path.exists():
        if read(path, limit=len(raw)) != raw:
            raise ValueError("Conflicting evidence")
        return
    with TemporaryDirectory(dir=path.parent) as folder:
        tmp = Path(folder) / "data"
        with tmp.open("xb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        if sha(tmp) != hashlib.sha256(raw).hexdigest():
            raise ValueError("Artifact write mismatch")
        os.link(tmp, path)
        sync_dir(path.parent)


def save(path, obj):
    publish(path, encode(obj | dict(sha256=identity(obj))).encode())


def load(path):
    data = json.loads(read(path, limit=4_000_000))
    if data.pop("sha256", None) != identity(data):
        raise ValueError("Evidence checksum failure")
    return data
