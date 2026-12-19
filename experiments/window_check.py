"""Exploratory check of the uninjected WASP-18 residual. No campaign writes."""

import argparse
import json
from pathlib import Path

import numpy as np
from injection_recovery import CONTROL, ROOT, read_observation, strongest

from exoseeker import science


def diagnose(objects):
    known = CONTROL["reference"]
    p = known["period_d"]
    data = []
    original = []
    for sector, (_, digest) in enumerate(sorted(CONTROL["products"].items()), 2):
        path = objects / digest
        _, obs = read_observation(path, sector)
        data.append(science.detrend(*obs))
        original.append(science.raw(path)[0])
    curve = science.combine(data)
    t, y, e = [curve[k] for k in ("t", "y", "e")]
    full = np.concatenate(original)
    epoch = known["epoch_bjd_tdb"] - 2457000

    def window(times, f):
        return float(abs(np.mean(np.exp(-2j * np.pi * f * (times - epoch)))))

    def fit(multipliers):
        columns = [np.ones_like(t)]
        for k in multipliers:
            angle = 2 * np.pi * k * (t - epoch) / p
            columns.extend([np.sin(angle), np.cos(angle)])
        x = np.column_stack(columns)
        coef, _, rank, _ = np.linalg.lstsq(x / e[:, None], (y - 1) / e, rcond=None)
        if rank != len(columns):
            raise ValueError("Singular harmonic design")
        return coef, x @ coef

    peaks = strongest(curve)
    half = peaks["duration"] / 2
    trial = peaks["period_d"]
    centres = peaks["transit_time"] + trial * np.unique(
        np.rint((full - peaks["transit_time"]) / trial)
    )
    samples = []
    for mid in centres:
        if np.any(abs(full - mid) < half):
            samples.append(
                [np.count_nonzero(abs(t - mid) < w) for w in (half, half / 2)]
            )
    frequencies = {}
    for k in (p / peaks["period_d"], 0.5, 1, 2, 4):
        coeff, _ = fit([k])
        frequencies[f"{k:.7f}"] = dict(
            window_before=window(full, k / p),
            window_masked=window(t, k / p),
            single_sinusoid_ppm=float(np.hypot(*coeff[1:]) * 1e6),
        )
    _, fitted = fit([1, 2])
    correction = strongest(curve | {"y": y - fitted})
    return dict(
        label="WASP-18 masked development diagnostics, no injections",
        known_period_d=p,
        frequencies_relative_to_orbit=frequencies,
        before=peaks,
        boxes_with_original_samples=len(samples),
        retained_full_box_and_central_half=np.sum(samples, axis=0).tolist(),
        after_removing_first_two_harmonics=correction,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--objects", type=Path, default=ROOT / "data" / "objects")
    print(json.dumps(diagnose(parser.parse_args().objects), allow_nan=False, indent=2))
