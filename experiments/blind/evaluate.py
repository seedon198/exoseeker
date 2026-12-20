"""Offline paired test of primary shape. Use the frozen cohort and split only."""

import argparse
import json
import os
import re
import time
from pathlib import Path

from astropy.io import fits

from exoseeker.store import encode, identity, sha
from experiments.pilot import fetch
from experiments.pilot import run as pilot
from experiments.prospective import methods

from . import score

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "results/blind"
CUTOFF = ROOT / "config/warning_cutoff.json"
PROTOCOL = Path(__file__).with_name("protocol.md")
PROTOCOL_HASH = "c919f4558e782ac86bf064b712f3a4ddb5c256d3fdbc3cebbb246463bdd01a60"


def recipe(role, pins):
    from . import inputs

    base = pilot.recipe()
    baseline = {
        "science_sha256": "1605a0a5a7888f0da8c1a5135a30d6b7fdb5825afc71857c8f411ca52c35c8cf",
        "runner_sha256": "86d4e8e6c2741d520b98e70bcb58f2ef92c9c14d6aa5d1a09afa476e7af52bda",
        "fetch_sha256": "de2d83b7863e449d75d9fc8b228faa39f59549b64bb2dc08f0bb375936d68a39",
        "lock_sha256": "3e6ad3dce1d99d1727845cebe85582a4a9af04c68850869868f770b05ca1d81c",
    }
    if any(base[k] != expected for k, expected in baseline.items()) or (
        sha(Path(methods.__file__))
        != "304bfd8f0c00e4dddeb1e9ac72201bed5a2090aceb22ce37e3c795a36b62e591"
    ):
        raise ValueError("Locked baseline or scoring dependency changed")
    return dict(
        schema="exoseeker.primary_shape.v1",
        cohort=role,
        protocol_sha256=sha(PROTOCOL),
        design_sha256=sha(ROOT / "config/blind.json"),
        splits_sha256=sha(ROOT / "config/blind_splits.json"),
        shape_sha256=sha(Path(score.__file__)),
        matching_sha256=sha(Path(methods.__file__)),
        evaluation_sha256=sha(Path(__file__)),
        inputs_sha256=sha(Path(inputs.__file__)),
        pins_sha256=sha(pins),
        **{key: base[key] for key in [*baseline, "platform", "python", "dependencies"]},
    )


def record(folder, out, run, info, pin):
    if (
        info.keys() != {"tic", "sector", "product"}
        or Path(info["product"]).name != info["product"]
        or not re.fullmatch("[0-9a-f]{64}", pin)
    ):
        raise ValueError("Expected only a product identity and SHA-256")
    path = folder / info["product"]
    fetch.check(path, info, pin)
    header = fits.getheader(path)
    expected = info | dict(
        source_url=fetch.location(info),
        product_sha256=pin,
        recipe=run,
        byte_count=path.stat().st_size,
        release=header["DATA_REL"],
        processor=header["PROCVER"],
    )
    target = out / f"result-{info['tic']}.json"
    if not target.exists():
        start = time.monotonic()
        measurement = score.measure(path)
        data = (
            expected
            | measurement
            | dict(elapsed_s=time.monotonic() - start, completed_utc=pilot.utc())
        )
        if sha(path) != pin:
            raise ValueError("FITS changed during measurement")
        fetch.publish(target, encode(data | dict(sha256=identity(data))).encode())
    return pilot.verify_record(target, expected)


def decision(calibration):
    """Only deterministic calibration quantities belong to the freeze."""
    if calibration["cohort"] != "calibration":
        raise ValueError("Cutoff requires calibration")
    hashes = {
        key: value for key, value in calibration.items() if key.endswith("_sha256")
    }
    # Elapsed time, completion time and enclosing file hashes vary on replay.
    hashes["quantities_sha256"] = identity(
        [
            {k: v for k, v in row.items() if k != "measurement_sha256"}
            for row in calibration["cases"]
        ]
    )
    return hashes | score.boundary(calibration["cases"])


def frozen_boundary(calibration):
    boundary = decision(calibration)
    if CUTOFF.is_symlink() or json.loads(CUTOFF.read_bytes()) != boundary:
        raise ValueError("Frozen cutoff or calibration provenance disagrees")
    return score.boundary(calibration["cases"])


def run(role, folder=FOLDER, out=FOLDER, freeze=False):
    if role not in ("calibration", "evaluation") or (role == "evaluation" and freeze):
        raise ValueError("Only calibration can be frozen")
    from . import inputs

    evaluation = role == "evaluation"
    if evaluation:
        # No evaluation file is opened until calibration and the freeze agree.
        cutoff_sha = sha(CUTOFF)
        frozen = frozen_boundary(run("calibration", folder, out))
    cfg, plan = inputs.design()
    if (
        sha(PROTOCOL) != PROTOCOL_HASH
        or cfg["protocol_sha256"] != PROTOCOL_HASH
        or any(cfg[k] != v for k, v in score.MATCH.items())
    ):
        raise ValueError("Frozen warning protocol changed")
    cases = inputs.cohort(role)
    pin_path = inputs.PINS if evaluation else inputs.CAL_PINS
    base = recipe(role, pin_path)
    pins = json.loads(pin_path.read_bytes())
    expected = {tic for group in plan[role] for tic in group["tics"]}
    other = "calibration" if evaluation else "evaluation"
    if any(expected.intersection(g["tics"]) for g in plan[other]):
        raise ValueError("Host overlap between partitions")
    if (
        not cases
        or len(expected) != len(cases)
        or expected != {r["tic"] for r in cases}
        or {c["kind"] for c in cases} != {"EB", "planet"}
        or len(pins) != len(cases)
        or set(pins) != {c["product"] for c in cases}
    ):
        raise ValueError("Incomplete or duplicate partition or pins")
    out.mkdir(parents=True, exist_ok=True)
    # Finish the whole cohort before comparing any recovered signal to labels.
    products = [{k: ref[k] for k in ("tic", "sector", "product")} for ref in cases]
    records = {
        info["tic"]: record(folder, out, base, info, pins[info["product"]])
        for info in products
    }
    if base != recipe(role, pin_path):
        raise ValueError("Changed recipe")
    rows = [
        score.describe(ref, records[ref["tic"]])
        | dict(
            measurement_sha256=sha(out / f"result-{ref['tic']}.json"),
            profile_sha256=identity(
                {k: records[ref["tic"]][k] for k in ("signal", "shape")}
            ),
        )
        for ref in cases
    ]
    if not evaluation:
        frozen = score.boundary(rows)
    report = (
        base
        | score.compare(rows, frozen, evaluation=evaluation)
        | dict(
            completed_utc=max(v["completed_utc"] for v in records.values()),
            scope="Selected validation controls only. No discovery, rejection or population inference.",
        )
    )
    if evaluation:
        if cutoff_sha != sha(CUTOFF):
            raise ValueError("Cutoff changed during evaluation")
        report.update(
            calibration_sha256=sha(out / "calibration.json"),
            cutoff_sha256=cutoff_sha,
        )
    fetch.publish(
        out / ("report.json" if evaluation else "calibration.json"),
        encode(report).encode(),
    )
    if freeze:
        payload = json.dumps(decision(report), indent=2, sort_keys=True) + "\n"
        fetch.publish(CUTOFF, payload.encode())
    return report


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("calibration", "evaluation"))
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--folder", type=Path, default=FOLDER)
    parser.add_argument("--output", type=Path, default=FOLDER)
    args = parser.parse_args()
    report = run(args.role, args.folder, args.output, args.freeze)
    print(
        json.dumps(
            {
                k: report[k]
                for k in ("metrics", "cutoff", "checks", "criterion_met")
                if k in report
            },
            indent=2,
        )
    )
