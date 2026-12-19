"""Local post hoc diagnostics for the two discordant EB controls. No ingestion."""

import csv
import json
import os
from pathlib import Path

import numpy as np
from astropy.timeseries import BoxLeastSquares

from exoseeker import science
from exoseeker.store import encode, identity, sha
from experiments.pilot import fetch
from experiments.pilot import run as pilot

ORIGINAL = "969bc28ff774a27864e7c7f7d81ab1ca683e411a9c7d6a1af75118f6a4124817"
HOSTS = (9727392, 25078924)


def profile(t, y, period, epoch):
    """100 equal phase bins centered at 0, .01, ... .99. No interpolation."""
    bins = np.floor(((t - epoch) / period % 1) * 100 + 0.5).astype(int) % 100
    if len(np.unique(bins)) != 100:
        raise ValueError("Incomplete phase coverage")
    med = np.array([np.median(y[bins == i]) for i in range(100)])
    levels = np.array(
        [
            np.median(med[i])
            for i in (
                np.arange(-1, 2),
                np.arange(24, 27),
                np.arange(49, 52),
                np.arange(74, 77),
            )
        ]
    )
    hi = np.mean(levels[[1, 3]])
    return dict(
        medians=med.tolist(),
        quarter_levels=levels.tolist(),
        primary_secondary_deficit_percent=(100 * (hi - levels[[0, 2]]) / hi).tolist(),
        phase_range_95_minus_5_percent=float(
            100 * np.ptp(np.percentile(med, [5, 95])) / hi
        ),
        point_range_95_minus_5_percent=float(
            100 * np.ptp(np.percentile(y, [5, 95])) / hi
        ),
    )


def unpack(res, i):
    keys = ("duration", "depth", "depth_err", "depth_snr", "transit_time")
    return dict(
        period_d=res.period[i], likelihood=res.power[i], **{k: res[k][i] for k in keys}
    )


def scan(bls, ref, limit):
    """Extend both coarse and fine duration grids. Keep other parameters fixed."""
    grid = science.GRID
    hours = grid["hours"] + list(range(6, limit + 1))
    coarse = bls.autopower(
        np.array(hours) / 24,
        minimum_period=grid["low_d"],
        maximum_period=grid["high_d"],
        frequency_factor=grid["frequency_factor"],
        oversample=grid["oversample"],
        objective="likelihood",
    )
    i = np.argmax(coarse.power)
    fine = np.arange(10, 10 * limit + 1) / 240
    peak = bls.power(
        np.linspace(
            max(grid["low_d"], coarse.period[max(0, i - 2)]),
            min(grid["high_d"], coarse.period[min(i + 2, len(coarse.period) - 1)]),
            81,
        ),
        fine,
        oversample=30,
        objective="likelihood",
    )
    best = unpack(peak, np.argmax(peak.power))
    probes = []
    for factor in (0.5, 1, 2):
        period = ref["period_d"] * factor
        # Durations wider than half a cycle would overlap the secondary window.
        fixed = bls.power(
            [period], fine[fine < period / 2], oversample=30, objective="likelihood"
        )
        probes.append(
            unpack(fixed, 0)
            | dict(factor=factor, in_band=grid["low_d"] <= period <= grid["high_d"])
        )
    return best, probes


def diagnose(ref, cfg, original, path):
    t, y, e, step = science.raw(path)
    curve = science.detrend(t, y, e, step)
    bls = BoxLeastSquares(t, curve["y"], dy=curve["e"])
    diagnostics = []
    for limit in (5, 10):
        best, probes = scan(bls, ref, limit)
        signal = science.vet(curve, best)
        if limit == 5 and signal != original:
            raise ValueError("Could not reproduce original signal")
        stats = bls.compute_stats(
            best["period_d"], best["duration"], best["transit_time"]
        )
        diagnostics.append(
            dict(
                max_hours=limit,
                peak=best,
                probes=probes,
                comparison=pilot.score(ref, signal, cfg),
                odd_even_secondary_percent=signal["odd_even_secondary_percent"],
                formal_errors_percent=[
                    float(stats[k][1] * 100)
                    for k in ("depth_odd", "depth_even", "depth_phased")
                ],
            )
        )
    p, start = ref["period_d"], ref["epoch_bjd_tdb"] - 2457000
    # Separate minima from broad modulation in the short-period control.
    # Equal elapsed-time halves, evaluated on the same catalog ephemeris.
    halves = []
    if ref["tic"] == 25078924:
        early = t < (t[0] + t[-1]) / 2
        for mask in (early, ~early):
            fold = profile(t[mask], curve["y"][mask], p, start)
            levels = np.array(fold["medians"])
            halves.append(
                fold
                | dict(
                    minimum_phase=int(np.argmin(levels)) / 100,
                    maximum_phase=int(np.argmax(levels)) / 100,
                )
            )
    return dict(
        time_halves_filtered=halves,
        reference=ref,
        diagnostics=diagnostics,
        raw_profile=profile(t, y / np.median(y), p, start),
        filtered_profile=profile(t, curve["y"], p, start),
    )


def run(root=fetch.OUTPUT):
    cfg = fetch.protocol()
    pins = fetch.product_pins()
    if (
        sha(root / "report.json") != ORIGINAL
        or sha(root / "eb.csv") != cfg["catalogs"]["eb.csv"]["sha256"]
    ):
        raise ValueError("Original report or catalog mismatch")
    report = json.loads((root / "report.json").read_bytes())
    with (root / "eb.csv").open() as stream:
        labels = {
            int(r["tess_id"]): r
            for r in csv.DictReader(stream)
            if r["signal_id"] == "1" and int(r["tess_id"]) in HOSTS
        }
    cases = []
    for tic in HOSTS:
        ref = next(c for c in cfg["cases"] if c["tic"] == tic)
        result = next(c for c in report["cases"] if c["tic"] == tic)
        measurement = root / f"result-{tic}.json"
        if sha(measurement) != result["measurement_sha256"]:
            raise ValueError("Original measurement mismatch")
        data = root / ref["product"]
        pin = fetch.check(data, ref, pins[data.name])
        diagnostics = diagnose(
            ref, cfg, json.loads(measurement.read_bytes())["signal"], data
        )
        cases.append(diagnostics | dict(catalog=labels[tic], fits_sha256=pin))
    return dict(
        schema="exoseeker.pilot_diagnostics.v1",
        sample="post hoc, two known EB controls",
        pilot_sha256=ORIGINAL,
        recipe=pilot.recipe(),
        script_sha256=sha(Path(__file__)),
        cases=cases,
    )


if __name__ == "__main__":
    os.umask(0o077)
    data = run()
    folder = fetch.ROOT / "results/pilot_diagnostics"
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / (identity(data) + ".json")
    fetch.publish(dest, encode(data).encode())
    print(dest)
