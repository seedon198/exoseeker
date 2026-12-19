"""Explicit, serial retrieval of the twelve development-independent controls."""

import argparse
import json
import os
import shutil
import time
from pathlib import Path

import requests

from exoseeker.store import sha
from experiments import partitions
from experiments.pilot import fetch
from experiments.pilot import run as pilot

from . import methods, selection
from .selection import FOLDER, PINS, PROTOCOL, ROOT, SPLITS, formatted

CAL_PINS = PINS.with_name("prospective_calibration_pins.json")
CUTOFF = PINS.with_name("prospective_cutoff.json")
FROZEN = "b705548ce29084aa8f1d604b5607c49acc3fa12ff9eadec65b380c8956847b79"
SPLIT_HASH = "2d0a8485bffdd20f14ac79998034480fff178c8d63663607b37951a35044d111"
METHOD_HASH = "304bfd8f0c00e4dddeb1e9ac72201bed5a2090aceb22ce37e3c795a36b62e591"
SELECTION_HASH = "d42dd398f13c9df91831e15161c7248457b96e414b71fc5f0cd7396ab5dadd4d"


def design():
    cfg = partitions.load(PROTOCOL, FROZEN)
    plan = partitions.load(SPLITS, SPLIT_HASH)
    partitions.validate(plan, protocol=PROTOCOL.read_bytes(), require_frozen=True)
    fetch.protocol()
    if (
        cfg["pilot_sha256"] != fetch.FROZEN
        or cfg["lock_sha256"] != sha(ROOT / "uv.lock")
        or sha(Path(pilot.__file__)) != cfg["pilot_runner_sha256"]
        or sha(Path(methods.__file__)) != METHOD_HASH
        or sha(Path(selection.__file__)) != SELECTION_HASH
        or selection.split(cfg) != plan
    ):
        raise ValueError("Changed prospective recipe")
    return cfg, plan


def cohort(role):
    cfg, plan = design()
    tics = {g["tics"][0] for g in plan[role]}
    return [r for r in cfg["cases"] if r["tic"] in tics]


def transfer(client, case, folder, limit, pin=None):
    path = folder / case["product"]
    if not path.exists():
        time.sleep(1)
        with client.get(
            fetch.location(case),
            stream=True,
            allow_redirects=False,
            headers={"Accept-Encoding": "identity"},
            timeout=(8, 25),
        ) as response:
            size = int(response.headers.get("Content-Length", 0))
            if response.status_code != 200 or not 0 < size <= limit:
                raise OSError(
                    f"Unsafe response HTTP {response.status_code}, {size} bytes"
                )
            content = bytearray()
            for part in response.iter_content(65536):
                if len(content) + len(part) > size:
                    raise ValueError("Excess response")
                content.extend(part)
            if len(content) != size:
                raise OSError("Truncated response")
            import tempfile

            with tempfile.NamedTemporaryFile(dir=folder) as tmp:
                tmp.write(content)
                tmp.flush()
                fetch.check(Path(tmp.name), case, pin)
                fetch.publish(path, bytes(content))
    if path.stat().st_size > limit:
        raise ValueError("Oversize product")
    return fetch.check(path, case, pin)


def acquire(role, folder=FOLDER, freeze=False):
    cfg, _ = design()
    cases = cohort(role)
    if role == "evaluation" and not CUTOFF.exists():
        raise ValueError("Freeze calibration before evaluation")
    filename = CAL_PINS if role == "calibration" else PINS
    pins = json.loads(filename.read_bytes()) if filename.exists() else {}
    if not pins and not freeze:
        raise ValueError("Missing original pins")
    folder.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(folder).free < 2**30:
        raise OSError("Low disk reserve")
    limit = cfg["max_per_product"]
    if len(cfg["cases"]) * limit > cfg["max_fits_bytes"]:
        raise ValueError("FITS budget exceeded")
    found = {}
    with requests.Session() as client:
        client.trust_env = False
        for ref in cases:
            name = ref["product"]
            pin = pins[name] if pins else None
            found[name] = transfer(client, ref, folder, limit, pin)
            print("verified", ref["tic"], flush=True)
    if freeze:
        fetch.publish(filename, formatted(found))
    return found


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=("calibration", "evaluation"))
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args()
    acquire(args.role, freeze=args.freeze)
