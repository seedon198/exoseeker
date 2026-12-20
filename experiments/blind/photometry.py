"""Post hoc photometry checks on verified primary-shape controls, without new searches."""

import argparse
import json
import math
from pathlib import Path

import numpy as np

from exoseeker import science
from exoseeker.store import sha
from experiments.blind import evaluate_audit, inputs


def diagnose(t, flux, signal, crowding):
    """Report data support separately from the original search and disposition."""
    t, flux = np.asarray(t, dtype=float), np.asarray(flux, dtype=float)
    depth = signal["depth_percent"]
    width = signal["duration_h"] / 24
    if (
        t.ndim != 1
        or flux.shape != t.shape
        or not t.size
        or t.size != signal["points"]
        or not np.isfinite(t).all()
        or not np.isfinite(flux).all()
        or (np.diff(t) <= 0).any()
        or not math.isfinite(depth)
        or not 0 < width < signal["period_d"]
        or not math.isfinite(signal["period_d"])
    ):
        raise ValueError("Unusable signal or cadences")
    invalid_fraction = not 0 < depth <= 100
    windows = []
    last = None
    for entry in signal["sampled_events"]:
        mid = entry["btjd"]
        if not math.isfinite(mid) or (last is not None and mid - last < width):
            raise ValueError("Unordered or overlapping event windows")
        last = mid
        values = flux[np.abs(t - mid) < width / 2]
        windows.append(
            dict(
                btjd=mid,
                points=int(values.size),
                recorded_points=entry["points"],
                nonpositive=int((values <= 0).sum()),
                median_e_per_s=float(np.median(values)) if values.size else None,
            )
        )
    weak = sum(
        e["median_e_per_s"] is not None and e["median_e_per_s"] <= 0 for e in windows
    )
    warnings = []
    if invalid_fraction:
        warnings.append("Box depth outside (0,100] percent at a unit baseline")
    if weak:
        warnings.append("Nonpositive median PDCSAP in a sampled window")
    if any(e["points"] != e["recorded_points"] for e in windows):
        warnings.append("Reconstructed window count differs from search")
    if not windows:
        warnings.append("No sampled windows")
    crowding_valid = (
        crowding is not None and math.isfinite(crowding) and 0 <= crowding <= 1
    )
    if not crowding_valid:
        warnings.append("Missing or invalid aperture crowding estimate")
    elif crowding < 0.5:
        warnings.append("Target supplies less than half of modeled aperture flux")
    return dict(
        depth_percent=depth,
        unit_baseline_depth_invalid=invalid_fraction,
        selected=int(t.size),
        nonpositive=int((flux <= 0).sum()),
        nonpositive_window_medians=weak,
        crowdsap=crowding if crowding_valid else None,
        warnings=warnings,
        windows=windows,
    )


def audit(folder):
    folder = Path(folder)
    verified = evaluate_audit.verify(folder)
    targets = []
    for role in ("calibration", "evaluation"):
        for case in inputs.cohort(role):
            tic = case["tic"]
            path = folder / case["product"]
            measurement = folder / f"result-{tic}.json"
            record = json.loads(measurement.read_bytes())
            header = science.validate(path, tic, case["sector"])
            t, flux, *_ = science.raw(path)
            result = diagnose(t, flux, record["signal"], header["CROWDSAP"])
            if sha(path) != record["product_sha256"]:
                raise ValueError("Observation changed during diagnosis")
            targets.append(
                dict(
                    role=role,
                    tic=tic,
                    name=case["name"],
                    sector=case["sector"],
                    product_sha256=record["product_sha256"],
                    measurement_sha256=sha(measurement),
                    **result,
                )
            )
    return dict(
        schema="exoseeker.photometry.v1",
        scope="Post hoc controls only. Original scores and denominators unchanged.",
        source_sha256=sha(Path(__file__)),
        report_sha256=verified["report_sha256"],
        controls=len(targets),
        flagged=sum(bool(r["warnings"]) for r in targets),
        invalid_depths=sum(r["unit_baseline_depth_invalid"] for r in targets),
        targets=targets,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=inputs.FOLDER)
    print(json.dumps(audit(parser.parse_args().folder), indent=2, allow_nan=False))
