"""One fixed rotating variable. No ingest or survey classification."""

import argparse
import json
import os
from pathlib import Path

import numpy as np
import requests
from astropy.coordinates import SkyCoord

from exoseeker import science
from exoseeker.store import encode, identity, sha
from experiments.pilot import fetch
from experiments.pilot import run as pilot

DESIGN = fetch.ROOT / "config/variable.json"
FROZEN = "b9f27dbbe5398a0b3ad2c1673d39e15542adae5515eb9ba60ed8c4b124e88930"
PIN = "3712346f8c5b3a6fbbd20a675be8f344529de1429bdc81c58d86b359d11d87aa"
OUTPUT = fetch.ROOT / "results/variable"


def design():
    if sha(DESIGN) != FROZEN:
        raise ValueError("Changed variable protocol")
    cfg = json.loads(DESIGN.read_bytes())
    base = fetch.protocol()
    if (
        cfg["pilot_protocol_sha256"] != fetch.FROZEN
        or cfg["pilot_runner_sha256"] != sha(Path(pilot.__file__))
        or cfg["period_relative"] != base["period_relative"]
        or fetch.LIMIT > cfg["max_fits_bytes"]
    ):
        raise ValueError("Changed pilot recipe")
    excluded = set(base["development_tics"]) | {r["tic"] for r in base["cases"]}
    for name in ("single", "multi"):
        excluded.add(json.loads((DESIGN.parent / f"{name}.json").read_bytes())["tic"])
    excluded.update(
        json.loads((fetch.ROOT / "experiments/calibration/design.json").read_bytes())[
            "hosts"
        ]
    )
    if cfg["tic"] in excluded:
        raise ValueError("Overlapping development control")
    return cfg


def amplitude(t, y, period):
    phase = 2 * np.pi * (t - t[0]) / period
    model = np.column_stack([np.ones_like(t), np.cos(phase), np.sin(phase)])
    coeff, _, rank, _ = np.linalg.lstsq(model, y, rcond=None)
    if rank != 3 or coeff[0] <= 0:
        raise ValueError("Degenerate modulation fit")
    return float(200 * np.hypot(*coeff[1:]) / coeff[0])


def compare(period, cfg):
    offsets = [
        dict(factor=f, relative_error=period / (cfg["rotation_d"] * f) - 1)
        for f in cfg["period_ratios"]
    ]
    closest = min(offsets, key=lambda row: abs(row["relative_error"]))
    return dict(
        offsets=offsets,
        nearest_ratio=closest["factor"],
        within_tolerance=abs(closest["relative_error"]) <= cfg["period_relative"],
    )


def run(folder=OUTPUT, download=False):
    cfg = design()
    path = folder / cfg["product"]
    if download and not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        with requests.Session() as client:
            client.trust_env = False
            fetch.transfer(client, cfg, path, PIN)
    fetch.check(path, cfg, PIN)
    meta = science.validate(path, cfg["tic"], cfg["sector"])
    distance = (
        SkyCoord(meta["RA_OBJ"], meta["DEC_OBJ"], unit="deg")
        .separation(SkyCoord(cfg["ra_deg"], cfg["dec_deg"], unit="deg"))
        .arcsec
    )
    if not 0 <= distance <= cfg["max_separation_arcsec"]:
        raise ValueError("Published coordinates disagree")
    signal = pilot.measure(path)
    t, y, e, step = science.raw(path)
    detrended = science.detrend(t, y, e, step)["y"]
    if sha(path) != PIN:
        raise ValueError("Input changed during analysis")
    return dict(
        schema="exoseeker.variable.v1",
        label="Development only, variable star. Origin unresolved.",
        design=cfg,
        design_sha256=FROZEN,
        runner_sha256=sha(Path(__file__)),
        pilot_recipe=pilot.recipe(),
        product_sha256=PIN,
        source=fetch.location(cfg),
        header=meta,
        separation_arcsec=float(distance),
        signal=signal,
        comparison=compare(signal["period_d"], cfg),
        rotation_peak_to_peak_percent=dict(
            pdcsap=amplitude(t, y, cfg["rotation_d"]),
            detrended=amplitude(t, detrended, cfg["rotation_d"]),
        ),
    )


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fetch", action="store_true", help="Obtain only the pinned FITS if missing"
    )
    result = run(download=parser.parse_args().fetch)
    target = OUTPUT / (identity(result) + ".json")
    fetch.publish(target, encode(result).encode())
    print(target)
    print(
        encode(
            result["signal"]
            | result["comparison"]
            | result["rotation_peak_to_peak_percent"]
        )
    )
