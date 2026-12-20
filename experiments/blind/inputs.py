"""Serial, bounded access to the frozen control light curves only."""

import argparse
import os
import re
import shutil
from pathlib import Path

import requests

from exoseeker.store import sha
from experiments import partitions
from experiments.pilot import fetch
from experiments.prospective.acquire import transfer
from experiments.prospective.selection import formatted
from scripts import next_partition

from . import cohort as selection

FOLDER = selection.FOLDER
PINS = selection.ROOT / "config/blind_pins.json"
CAL_PINS = selection.ROOT / "config/blind_calibration_pins.json"
FROZEN = "6cf71448dbe43be4e0bb106db0f347aa943edf157477e51160514a5f4c62a7ac"
SPLIT_HASH = "ec5d9cfd8e2961c704a2d30eaa52553ec8525c014cba7180f271be7399861fd9"


def design():
    cfg = partitions.load(selection.PROTOCOL, FROZEN)
    plan = partitions.load(selection.SPLITS, SPLIT_HASH)
    fetch.protocol()
    if (
        cfg["lock_sha256"] != sha(selection.ROOT / "uv.lock")
        or cfg["protocol_sha256"] != sha(selection.METHOD)
        or cfg["selection_sha256"] != sha(Path(selection.__file__))
        or selection.split(cfg) != plan
    ):
        raise ValueError("Changed blind cohort design")
    if ("blind", SPLIT_HASH) in next_partition.OPENED:
        # Revalidate the chronological ledger, including this split, on replay.
        next_partition.history()
    else:
        next_partition.validate(
            plan, protocol=selection.PROTOCOL.read_bytes(), require_frozen=True
        )
    return cfg, plan


def cohort(role):
    if role not in ("calibration", "evaluation"):
        raise ValueError("Expected a registered control partition")
    cfg, plan = design()
    tics = {r["tics"][0] for r in plan[role]}
    return [case for case in cfg["cases"] if case["tic"] in tics]


def acquire(role, folder=FOLDER, *, freeze=False):
    cfg, _ = design()
    cases = cohort(role)
    if role == "evaluation":
        from . import evaluate

        if not evaluate.CUTOFF.is_file() or evaluate.CUTOFF.is_symlink():
            raise ValueError("Freeze the warning cutoff before evaluation")
        evaluate.frozen_boundary(evaluate.run("calibration", folder=folder, out=folder))
    path = CAL_PINS if role == "calibration" else PINS
    if path.is_symlink():
        raise ValueError("Unsafe input pins")
    pins = partitions.load(path) if path.exists() else None
    if pins is None:
        if not freeze or path.exists():
            raise ValueError("Missing original product pins")
        pins = {}
    elif (
        not isinstance(pins, dict)
        or set(pins) != {c["product"] for c in cases}
        or any(
            not isinstance(v, str) or not re.fullmatch("[0-9a-f]{64}", v)
            for v in pins.values()
        )
    ):
        raise ValueError("Incomplete or invalid product pins")
    limit = cfg["max_per_product"]
    if len(cfg["cases"]) * limit > cfg["max_fits_bytes"]:
        raise ValueError("FITS budget exceeded")
    if folder.is_symlink():
        raise ValueError("Unsafe study directory")
    folder.mkdir(parents=True, exist_ok=True)
    found = {}
    with requests.Session() as client:
        client.trust_env = False
        for ref in cases:
            name = ref["product"]
            if shutil.disk_usage(folder).free < 2**30 + limit:
                raise OSError("Low disk reserve")
            if (folder / name).is_symlink():
                raise ValueError("Unsafe FITS cache")
            found[name] = transfer(client, ref, folder, limit, pins.get(name))
            print("verified", ref["tic"], flush=True)
    if freeze:
        fetch.publish(path, formatted(found))
    return found


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("calibration", "evaluation"))
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--folder", type=Path, default=FOLDER)
    args = parser.parse_args()
    acquire(args.role, args.folder, freeze=args.freeze)
