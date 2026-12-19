"""Score verified blind passes and render observed flux around each peak."""

import argparse
import hashlib
import io
import math
import os
from pathlib import Path

import numpy as np

from exoseeker.store import encode, sha
from experiments.pilot.fetch import publish

from .search import OUTPUT, omitted, plan, recipe, run


def compare(signal, labels, settings, seen):
    events = signal["sampled_events"]
    comparisons = []
    matches = []
    for ref in labels:
        p = ref["period_d"]
        dt = [
            math.remainder(e["btjd"] - (ref["epoch_bjd_tdb"] - 2457000), p) * 1440
            for e in events
        ]
        ratio = signal["period_d"] / p
        tolerance = settings["period_relative"]
        alias = next((a for a in (0.5, 2.0) if abs(ratio / a - 1) <= tolerance), None)
        endpoints = [dt[0], dt[-1]] if dt else []
        passed = (
            abs(ratio - 1) <= tolerance
            and len(events) >= settings["minimum_sampled_events"]
            and all(abs(v) <= settings["epoch_max_abs_min"] for v in endpoints)
        )
        comparisons.append(
            dict(
                name=ref["name"],
                ratio=ratio,
                possible_alias=alias,
                endpoint_errors_min=endpoints,
                matched=passed,
            )
        )
        if passed:
            matches.append(ref["name"])
    name = matches[0] if len(matches) == 1 else None
    outcome = (
        "ambiguous"
        if len(matches) > 1
        else "unmatched"
        if not matches
        else "repeated"
        if name in seen
        else "recovered"
    )
    return dict(name=name, outcome=outcome, comparisons=comparisons)


def grade(records, cfg):
    seen = set()
    rows = []
    for r in records:
        signal = r["signal"]
        detail = compare(signal, cfg["labels"], cfg, seen)
        if detail["outcome"] == "recovered":
            seen.add(detail["name"])
        rows.append(
            detail
            | dict(
                index=r["header"]["index"],
                points=r["header"]["points"],
                removed=r["masked"],
                events=len(signal["sampled_events"]),
                signal=signal,
                checkpoint_sha256=r["checkpoint_sha256"],
                elapsed_s=r["elapsed_s"],
            )
        )
    return rows, sorted(seen), sorted({r["name"] for r in cfg["labels"]} - seen)


def phase(t, s):
    dt = t - (s["epoch_bjd_tdb"] - 2457000)
    return (dt - np.rint(dt / s["period_d"]) * s["period_d"]) * 24


def chart(curve, rows, cfg):
    from matplotlib.figure import Figure

    fig = Figure(figsize=(11.0, 8.4), facecolor="white")
    axes = fig.subplots(3, 1, sharex=True)
    fig.subplots_adjust(left=0.103, right=0.974, top=0.83, bottom=0.135, hspace=0.55)
    fig.text(
        0.055,
        0.94,
        "TOI-270     /     Three iterative BLS searches",
        fontsize=19,
        weight="bold",
        color="#143047",
    )
    fig.text(
        0.055,
        0.9,
        "TESS sectors 3–5  •  PDCSAP  •  Each pass excludes earlier fitted transit windows",
        fontsize=11,
        color="#37576a",
    )
    keep = np.ones_like(curve["t"], dtype=bool)
    for axis, row in zip(axes, rows, strict=True):
        signal = row["signal"]
        x = phase(curve["t"][keep], signal)
        y = (curve["y"][keep] - 1.0) * 1e6
        use = np.abs(x) < 4.0
        x, y = x[use], y[use]
        bins = np.floor(x * 10).astype(int)
        medians = [
            (np.median(x[bins == i]), np.median(y[bins == i]))
            for i in np.unique(bins)
            if np.sum(bins == i) >= 3
        ]
        width = signal["duration_h"] / 2
        axis.axvspan(-width, width, color="#f6d9a0", alpha=0.45)
        axis.scatter(x, y, s=3, c="#66839a", alpha=0.23, lw=0)
        if medians:
            axis.scatter(*zip(*medians), s=11, c="#057f78", lw=0)
        axis.axhline(0, color="#57758b", lw=0.6, ls="--")
        axis.set_xlim(-4.0, 4.0)
        lo, hi = np.percentile(y, [0.5, 99.5])
        axis.set_ylim(
            min(lo, -signal["depth_percent"] * 1e4) * 1.25, max(hi, 100) * 1.25
        )
        label = row["name"] or row["outcome"]
        axis.set_title(
            f"Pass {row['index']}    {label}    •    {signal['period_d']:.6f} d    •    {row['events']} sampled events",
            loc="left",
            fontsize=11,
            color="#143047",
            pad=7,
            weight="bold",
        )
        axis.set_ylabel("Flux (ppm)", fontsize=10, color="#37576a")
        axis.tick_params(colors="#37576a", labelsize=9, length=3)
        axis.spines[["top", "right"]].set_visible(False)
        for side in ["left", "bottom"]:
            axis.spines[side].set_color("#8c9caa")
        keep &= ~omitted(curve["t"], signal, cfg["mask_half_widths"])
    axes[-1].set_xlabel("Time from fitted center (hours)", fontsize=10, color="#37576a")
    fig.text(
        0.055,
        0.035,
        "Grey points show individual samples. Teal shows 6-minute medians. Gold marks the fitted width. Extreme points can lie beyond the axes.",
        color="#37576a",
        fontsize=9,
    )
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=160)
    return buf.getvalue()


def build(folder=OUTPUT, out=OUTPUT):
    cfg, _ = plan()
    if not all(
        (out / f"pass-{i}.json").is_file() for i in range(1, cfg["iterations"] + 1)
    ):
        raise ValueError("Complete the blind measurement pass before scoring")
    curve, records = run(folder, out)
    rows, recovered, missed = grade(records, cfg)
    image = chart(curve, rows, cfg)
    publish(out / "folded.png", image)
    result = recipe() | dict(
        tic=cfg["tic"],
        report_code_sha256=sha(Path(__file__)),
        completed_utc=records[-1]["completed_utc"],
        reference=cfg["labels"],
        passes=rows,
        baseline_d=float(np.ptp(curve["t"])),
        recovered=recovered,
        missed=missed,
        plot_sha256=hashlib.sha256(image).hexdigest(),
        limitations="One preselected host with known multiplicity. Iterations share photometry. No threshold calibration or novelty assessment.",
    )
    target = out / "report.json"
    publish(target, encode(result).encode())
    publish(out / "report.sha256", (sha(target) + "\n").encode())
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, default=OUTPUT)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    result = build(args.inputs, args.output)
    print("Recovered", result["recovered"], "Missed", result["missed"])
