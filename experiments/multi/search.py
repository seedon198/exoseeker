"""Iterative BLS on a single frozen validation target. No search queue or submissions."""

import argparse
import hashlib
import json
import os
import platform
import time
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import numpy as np

from exoseeker import science
from exoseeker.store import encode, identity, sha
from experiments.pilot import fetch

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "results/multi"
DESIGN = "30db7d1c8598587da7951aba5c67bd6dba1ae11566b21e7b0f46cd01136a387c"
PINS = "c6ea8c91d0a86e8a04af7884a86de07e28582aab26d1bbb841b48e184559b729"


def plan():
    src = ROOT / "config/multi.json"
    pin_path = ROOT / "config/multi_pins.json"
    if sha(src) != DESIGN or sha(pin_path) != PINS:
        raise ValueError("Control roster or pins changed")
    cfg = json.loads(src.read_text())
    if sha(Path(science.__file__)) != cfg["science_sha256"]:
        raise ValueError("Changed science code")
    pins = json.loads(pin_path.read_text())
    if set(pins) != {c["product"] for c in cfg["products"]}:
        raise ValueError("Incorrect product list")
    return cfg, pins


def recipe():
    return dict(
        schema="exoseeker.multi.v1",
        sample="multi-planet validation only",
        design_sha256=DESIGN,
        pins_sha256=PINS,
        science_sha256=sha(Path(science.__file__)),
        search_sha256=sha(Path(__file__)),
        helper_sha256=sha(Path(fetch.__file__)),
        lock_sha256=sha(ROOT / "uv.lock"),
        platform=platform.platform(),
        python=platform.python_version(),
        dependencies={
            k: version(k) for k in ("numpy", "scipy", "astropy", "matplotlib")
        },
    )


def load(folder, products, pins, prep):
    curves = []
    for item in products:
        name = item["product"]
        path = folder / name
        fetch.check(path, item, pins[name])
        c = science.detrend(*science.raw(path, prep), prep)
        c["sector"] = np.full(c["t"].shape, item["sector"])
        curves.append(c)
    return science.combine(curves)


def omitted(t, signal, factor):
    p = signal["period_d"]
    dt = t - (signal["epoch_bjd_tdb"] - 2457000)
    return np.abs(dt - np.rint(dt / p) * p) <= factor * signal["duration_h"] / 24


def measure(curve, grid):
    return science.vet(curve, science.search(curve["t"], curve["y"], curve["e"], grid))


def encode_ranges(mask):
    # Half-open pairs of indices in the original time-ordered combined curve.
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
    return edges.reshape(-1, 2).tolist()


def verify_cache(path, header):
    if path.is_symlink() or not 0 < path.stat().st_size < 1_000_000:
        raise ValueError("Unexpected checkpoint file")
    record = json.loads(path.read_text())
    if record.pop("sha256", None) != identity(record) or record["header"] != header:
        raise ValueError("Changed checkpoint or different search recipe")
    return record


def passes(curve, settings, out):
    spec = recipe()
    keep = np.ones_like(curve["t"], dtype=bool)
    records = []
    parent = None
    for index in range(1, settings["iterations"] + 1):
        header = dict(
            index=index,
            parent=parent,
            recipe=spec,
            kept_sha256=hashlib.sha256(keep.tobytes()).hexdigest(),
            points=int(keep.sum()),
        )
        target = out / f"pass-{index}.json"
        if not target.exists():
            part = {k: v[keep] for k, v in curve.items()}
            start = time.monotonic()
            peak = measure(part, settings["grid"])
            elapsed = time.monotonic() - start
            masked = (
                keep & omitted(curve["t"], peak, settings["mask_half_widths"])
                if index < settings["iterations"]
                else np.zeros_like(keep)
            )
            if spec != recipe():
                raise ValueError("Search environment changed")
            item = dict(
                header=header,
                signal=peak,
                elapsed_s=elapsed,
                masked=int(masked.sum()),
                mask_ranges=encode_ranges(masked),
                completed_utc=datetime.now(UTC)
                .isoformat(timespec="seconds")
                .replace("+00:00", "Z"),
            )
            fetch.publish(target, encode(item | dict(sha256=identity(item))).encode())
        record = verify_cache(target, header)
        remove = (
            keep & omitted(curve["t"], record["signal"], settings["mask_half_widths"])
            if index < settings["iterations"]
            else np.zeros_like(keep)
        )
        if (
            encode_ranges(remove) != record["mask_ranges"]
            or int(remove.sum()) != record["masked"]
        ):
            raise ValueError("Inconsistent removal mask")
        keep &= ~remove
        parent = sha(target)
        records.append(record | dict(checkpoint_sha256=parent))
        print(f"Verified pass {index}", flush=True)
    return records


def run(folder=OUTPUT, out=OUTPUT, download=False):
    cfg, pins = plan()
    if download:
        fetch.retrieve(folder, cfg["products"], pins)
    out.mkdir(parents=True, exist_ok=True)
    curve = load(folder, cfg["products"], pins, cfg["prep"])
    records = passes(
        curve, {k: cfg[k] for k in ("iterations", "grid", "mask_half_widths")}, out
    )
    return curve, records


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, default=OUTPUT)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    run(args.inputs, args.output, args.download)
