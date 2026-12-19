"""Offline evaluation of a single catalogued false alarm with the frozen pilot code."""

import argparse
import hashlib
import json
import math
import os
import shutil
from pathlib import Path

if __name__ == "__main__":
    for key in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
    ):
        os.environ[key] = "1"

import numpy as np
import requests

from exoseeker import science
from exoseeker.store import encode, identity, sha

from ..pilot import fetch, run

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/instrumental"
PROTOCOL = "c896f97cc86af09916d7824d09a5492aa35ca30912ab95e5144e75dacda74c7a"
PIN = "83133bf1a1ea2954d5327769ec0a38e7d850bc8cac535f831b468ddb2ad1f602"
REFERENCE = "86b751afbd54acfa8a6711d9446afca30b74a60e7b8be16515691665884cdd6c"


def read_config(name, digest):
    path = ROOT / "config" / name
    if path.is_symlink() or path.stat().st_size > 8192:
        raise ValueError("Invalid experiment config")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Altered experiment config")
    return json.loads(raw)


def protocol():
    cfg = read_config("instrumental.json", PROTOCOL)
    for name, module in (("science", science), ("fetch", fetch), ("runner", run)):
        if sha(Path(module.__file__)) != cfg[name + "_sha256"]:
            raise ValueError("Original detector and acquisition code required")
    return cfg


def recipe(cfg):
    versions = run.recipe()
    return dict(
        schema=cfg["schema"],
        sample=cfg["sample"],
        protocol_sha256=PROTOCOL,
        driver_sha256=sha(Path(__file__)),
        **{
            key: versions[key]
            for key in (
                "science_sha256",
                "runner_sha256",
                "fetch_sha256",
                "lock_sha256",
                "python",
                "platform",
                "dependencies",
            )
        },
    )


def product(cfg, download=False):
    if OUT.resolve() != OUT:
        raise ValueError("Unexpected study directory")
    path = OUT / cfg["product"]
    if download and not path.exists() and not path.is_symlink():
        OUT.mkdir(parents=True, exist_ok=True, mode=0o700)
        if shutil.disk_usage(OUT).free < 2**30:
            raise OSError("Insufficient free space")
        with requests.Session() as client:
            client.trust_env = False
            fetch.transfer(client, cfg, path, PIN)
        receipt = dict(
            protocol=PROTOCOL,
            product_sha256=PIN,
            bytes=cfg["bytes"],
            source=fetch.location(cfg),
            accessed_utc=run.utc(),
        )
        fetch.publish(
            OUT / "receipt.json",
            encode(receipt | dict(sha256=identity(receipt))).encode(),
        )
    fetch.check(path, cfg, PIN)
    if path.stat().st_size != cfg["bytes"]:
        raise ValueError("Unexpected product size")
    return path


def association(signal, cfg, ref):
    """Single peak only. Harmonic agreement never changes the primary outcome."""
    events = signal["sampled_events"]
    endpoints = [events[0], events[-1]] if events else []
    t0 = ref["epoch_bjd"] - 2457000
    matches = []
    for ratio in [1.0, *cfg["diagnostic_ratios"]]:
        expected = ref["period_d"] * ratio
        rel = signal["period_d"] / expected - 1
        offsets = [
            math.remainder(e["btjd"] - t0, min(expected, ref["period_d"])) * 1440
            for e in endpoints
        ]
        match = (
            abs(rel) <= cfg["period_relative"]
            and len(events) >= cfg["minimum_events"]
            and all(abs(dt) <= cfg["endpoint_minutes"] for dt in offsets)
        )
        matches.append(
            dict(
                ratio=ratio,
                relative_period_error=rel,
                endpoint_residuals_min=offsets,
                matched=match,
            )
        )
    outcome = "unresolved"
    if matches[0]["matched"]:
        outcome = "matched flagged" if signal["flags"] else "matched unflagged"
    return dict(outcome=outcome, comparisons=matches)


def coverage(t, y, ref):
    t0, p, half = ref["epoch_bjd"] - 2457000, ref["period_d"], ref["duration_h"] / 48
    windows = []
    for i in range(math.ceil((t[0] - t0) / p), math.floor((t[-1] - t0) / p) + 1):
        center = t0 + i * p
        samples = y[np.abs(t - center) <= half]
        windows.append(
            dict(
                btjd=center,
                count=len(samples),
                median_depth_percent=float(100 * (1 - np.median(samples)))
                if len(samples)
                else None,
            )
        )
    return windows


def score(cfg, path, folder, run_info):
    expected = dict(
        product=cfg["product"],
        tic=cfg["tic"],
        sector=cfg["sector"],
        product_sha256=PIN,
        source_url=fetch.location(cfg),
        recipe=run_info,
    )
    blind = folder / f"result-{cfg['tic']}.json"
    record = run.verify_record(blind, expected)
    ref = read_config("instrumental_reference.json", REFERENCE)
    if any(ref[k] != cfg[k] for k in ("tic", "name", "sector")):
        raise ValueError("Reference identity mismatch")
    curve = science.detrend(*science.raw(path))
    score = dict(
        reference=ref,
        reference_sha256=REFERENCE,
        blind_sha256=sha(blind),
        diagnostic_windows=coverage(curve["t"], curve["y"], ref),
        **association(record["signal"], cfg, ref),
    )
    if sha(path) != PIN:
        raise ValueError("Product changed during scoring")
    target = folder / "score.json"
    fetch.publish(target, encode(score | dict(sha256=identity(score))).encode())
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["fetch", "blind", "score"])
    stage = parser.parse_args().stage
    cfg = protocol()
    path = product(cfg, download=stage == "fetch")
    if stage == "fetch":
        print(path)
        return
    run_info = recipe(cfg)
    folder = OUT / identity(run_info)
    if folder.is_symlink():
        raise ValueError("Invalid experiment folder")
    if stage == "blind":
        folder.mkdir(exist_ok=True)
        run.blind_record(
            (cfg["tic"], cfg["sector"], cfg["product"]), PIN, run_info, OUT, folder
        )
        print(folder / f"result-{cfg['tic']}.json")
    else:
        print(score(cfg, path, folder, run_info))


if __name__ == "__main__":
    main()
