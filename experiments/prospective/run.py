"""Offline prospective validation. Complete each blind pass before comparing labels."""

import argparse
import json
import os
import time
from pathlib import Path

from astropy.io import fits

from exoseeker.store import encode, identity, sha
from experiments.pilot import fetch
from experiments.pilot import run as pilot

from . import acquire, methods
from .acquire import CAL_PINS, CUTOFF, FROZEN, METHOD_HASH, SPLIT_HASH, cohort, design
from .selection import FOLDER, PINS, formatted


def recipe(role):
    base = pilot.recipe()
    return dict(
        schema="exoseeker.prospective.v1",
        cohort=role,
        design_sha256=FROZEN,
        splits_sha256=SPLIT_HASH,
        method_sha256=METHOD_HASH,
        runner_sha256=sha(Path(__file__)),
        acquire_sha256=sha(Path(acquire.__file__)),
        pins_sha256=sha(CAL_PINS if role == "calibration" else PINS),
        **{
            k: base[k]
            for k in [
                "python",
                "platform",
                "dependencies",
                "science_sha256",
                "fetch_sha256",
                "lock_sha256",
            ]
        },
    )


def record(folder, out, recipe, info, pin, settings):
    path = folder / info["product"]
    fetch.check(path, info, pin)
    header = fits.getheader(path)
    target = out / f"result-{info['tic']}.json"
    expected = info | dict(
        source_url=fetch.location(info),
        product_sha256=pin,
        recipe=recipe,
        byte_count=path.stat().st_size,
        release=header["DATA_REL"],
        processor=header["PROCVER"],
    )
    if not target.exists():
        start = time.monotonic()
        measurement = methods.measure(path, settings)
        elapsed = time.monotonic() - start
        if sha(path) != pin:
            raise ValueError("FITS changed during measurement")
        data = (
            expected | measurement | dict(completed_utc=pilot.utc(), elapsed_s=elapsed)
        )
        fetch.publish(target, encode(data | dict(sha256=identity(data))).encode())
    return pilot.verify_record(target, expected)


def check_boundary(calibration):
    boundary = json.loads(CUTOFF.read_bytes())
    if calibration["cohort"] != "calibration" or boundary != decision(calibration):
        raise ValueError("Frozen calibration disagrees")
    return boundary["cutoff"]


def decision(report):
    return dict(
        design_sha256=FROZEN,
        splits_sha256=SPLIT_HASH,
        method_sha256=METHOD_HASH,
        calibration_pins_sha256=sha(CAL_PINS),
        cutoff=report["cutoff"],
        contributing_hosts=[
            r["tic"]
            for r in report["cases"]
            if r["kind"] == "planet"
            and r["matched"]
            and not r["before"]
            and r["score"] is not None
        ],
    )


def run(role, folder=FOLDER, out=FOLDER, freeze=False):
    if role not in ("calibration", "evaluation"):
        raise ValueError("Unknown cohort")
    if role == "evaluation":
        if freeze:
            raise ValueError("Evaluation cannot change calibration")
        # Rebuild from verified checkpoints and require exact cutoff agreement.
        calibration = run("calibration", folder, out)
        cutoff = check_boundary(calibration)
    cfg, _ = design()
    cases = cohort(role)
    path = CAL_PINS if role == "calibration" else PINS
    pins = json.loads(path.read_bytes())
    if set(pins) != {c["product"] for c in cases}:
        raise ValueError("Incomplete FITS pins")
    out.mkdir(parents=True, exist_ok=True)
    source = recipe(role)
    inputs = [{k: r[k] for k in ("tic", "sector", "product")} for r in cases]
    records = {
        info["tic"]: record(
            folder, out, source, info, pins[info["product"]], cfg["diagnostic"]
        )
        for info in inputs
    }
    if source != recipe(role):
        raise ValueError("Changed recipe")
    rows = [
        methods.describe(r, records[r["tic"]], cfg)
        | dict(
            product=r["product"],
            measurement_sha256=sha(out / f"result-{r['tic']}.json"),
        )
        for r in cases
    ]
    if role == "calibration":
        cutoff = methods.calibrate(rows, cfg)
    rows = [methods.apply(row, cutoff) for row in rows]
    metrics = methods.summarize(rows)
    report = source | dict(
        cases=rows,
        cutoff=cutoff,
        metrics=metrics,
        completed_utc=max(row["completed_utc"] for row in records.values()),
        limitations="Selected validation controls. No population rates, automatic exclusions or new candidates.",
    )
    if role == "evaluation":
        report.update(
            calibration_sha256=sha(out / "calibration.json"),
            decision_sha256=sha(CUTOFF),
            criterion_met=bool(
                metrics["EB"]["new_warnings"]["n"]
                and metrics["planet"]["matched"]["n"]
                and not metrics["planet"]["new_warnings"]["n"]
            ),
        )
    filename = "calibration.json" if role == "calibration" else "report.json"
    fetch.publish(out / filename, encode(report).encode())
    if freeze:
        fetch.publish(CUTOFF, formatted(decision(report)))
    return report


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=("calibration", "evaluation"))
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--output", type=Path, default=FOLDER)
    args = parser.parse_args()
    print(
        json.dumps(
            run(args.role, out=args.output, freeze=args.freeze)["metrics"], indent=2
        )
    )
