"""Verify the fixed offline development grid and export its measured map and data."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import tempfile
import zipfile
from importlib.metadata import version
from pathlib import Path

from matplotlib.figure import Figure

from experiments import paired_trials as pt


def verify(folder):
    """Read one snapshot. Recompute all displayed counts from verified byte hashes."""
    summary = json.loads((folder / "summary.json").read_bytes())
    cases = list(pt.plan())
    if summary["completed"] != len(cases):
        raise ValueError("Wait for all trials")
    key = summary["recipe"]
    if not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("Unexpected recipe identifier")
    path = folder / key
    recipe = path / "recipe.json"
    if path.is_symlink() or recipe.is_symlink() or pt.ir.digest(recipe) != key:
        raise ValueError("Invalid recipe")
    settings = json.loads(recipe.read_bytes())
    if settings["config"] != pt.CFG or settings["label"] != pt.LABEL:
        raise ValueError("Unsupported paired design")
    cache = pt.cached(path, key, cases)
    if len(cache) != len(cases):
        raise ValueError("Missing trial checkpoints")
    signatures, records, times = zip(*(cache[i] for i in range(len(cases))))
    actual = pt.summarize(records, key, list(signatures), len(cases), max(times))
    if actual != summary:
        raise ValueError("Summary does not agree with trial checkpoints")
    return summary, settings, records


def plot(summary):
    """Color encodes the recovery fraction. Each cell also carries its denominator."""
    fig = Figure(figsize=(11, 6.6), facecolor="#f5f7fb")
    fig.text(
        0.06,
        0.93,
        "Paired recovery on TESS light curves",
        size=21,
        weight="bold",
        color="#102741",
    )
    fig.text(
        0.06,
        0.87,
        "Synthetic injections   /   Development only   /   WASP-18 (S2 + S3) and WASP-4 (S2)",
        size=12,
        color="#31536a",
    )
    bins = pt.CFG["period_bins_d"]
    ratios = pt.CFG["radius_ratios"]
    for i, (arm, title) in enumerate(
        zip(pt.ARMS, ["Mask known events", "Subtract phase template"], strict=True)
    ):
        ax = fig.add_axes([0.07 + i * 0.46, 0.39, 0.392, 0.33])
        cells = summary["cells"]
        matrix = [
            [
                next(c for c in cells if c["radius_ratio"] == k and c["period"] == p)
                for k in ratios
            ]
            for p in bins
        ]
        ax.imshow(
            [[c[arm] / c["n"] for c in row] for row in matrix],
            vmin=0,
            vmax=1,
            cmap="Blues",
            aspect="auto",
        )
        for y, row in enumerate(matrix):
            for x, c in enumerate(row):
                ax.text(
                    x,
                    y - 0.1,
                    f"{c[arm]} / {c['n']}",
                    color="white" if c[arm] / c["n"] >= 0.57 else "#0c2944",
                    weight="bold",
                    ha="center",
                    va="center",
                    size=14,
                )
                lo, hi = c[arm + "_bounds"]
                ax.text(
                    x,
                    y + 0.17,
                    f"{lo:.0%} – {hi:.0%}",
                    color="white" if c[arm] / c["n"] >= 0.57 else "#0c2944",
                    ha="center",
                    va="center",
                    size=10,
                )
        ax.set_xticks(range(len(ratios)), [f"{k:.3f}" for k in ratios])
        ax.set_xlabel("Injected planet-to-star radius ratio", labelpad=8)
        ax.set_yticks(range(len(bins)), [f"{a}–{b} d" for a, b in bins])
        ax.tick_params(length=0, pad=8)
        for side in ax.spines.values():
            side.set_visible(False)
        ax.set_title(
            f"{title}   ·   {summary[arm]} / {summary['injections']}",
            pad=14,
            loc="left",
            size=13,
            weight="bold",
            color="#102741",
        )
    fig.text(
        0.06,
        0.21,
        "Cells show recoveries / injections and marginal 95% Monte Carlo bounds conditional on these two hosts.",
        size=11,
        color="#102741",
    )
    fig.text(
        0.06,
        0.16,
        f"No-injection trigger counts (mask, subtract)   {summary['triggers']['masked']} and {summary['triggers']['subtracted']} of {summary['controls']} paired controls. The threshold is uncalibrated.",
        size=11,
        color="#102741",
    )
    fig.text(
        0.06,
        0.11,
        "No survey completeness or false-positive rate follows from this experiment.",
        size=11,
        color="#102741",
    )
    fig.text(
        0.06,
        0.04,
        f"Recipe   {summary['recipe']}",
        size=9,
        color="#31536a",
        family="monospace",
    )
    image = io.BytesIO()
    fig.savefig(image, format="png", dpi=150)
    return image.getvalue()


def table(records):
    rows = []
    for i, row in enumerate(records):
        case = row["case"]
        for arm in pt.ARMS:
            peak = row[arm]
            truth = row.get("truth", {})
            rows.append(
                dict(
                    label=pt.LABEL,
                    index=i,
                    tic=case["tic"],
                    kind=case["kind"],
                    method=arm,
                    true_period_d=truth.get("period_d"),
                    true_epoch_btjd=truth.get("epoch_btjd"),
                    radius_ratio=truth.get("radius_ratio"),
                    true_duration_d=truth.get("duration_d"),
                    injected_max_ppm=row.get("depth_ppm"),
                    overlap=row.get("overlapping_centers"),
                    peak_period_d=peak["period_d"],
                    peak_epoch_btjd=peak["transit_time"],
                    peak_duration_d=peak["duration"],
                    peak_depth=peak["depth"],
                    formal_snr=peak["depth_snr"],
                    observable_boxes=peak["boxes"],
                    trigger=peak["trigger"],
                    observable_injected=peak.get("observable"),
                    alias=peak.get("period_alias"),
                    recovered=peak.get("recovered"),
                    timing_match=peak.get("match"),
                    confounded=peak.get("confounded"),
                    shared_retention=peak.get("shared_retention"),
                )
            )
    file = io.StringIO()
    writer = csv.DictWriter(file, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    return file.getvalue().encode()


def publish(dest, raw, extension):
    key = hashlib.sha256(raw).hexdigest()
    path = dest / (key + extension)
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=dest) as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
            if pt.ir.digest(Path(f.name)) != key:
                raise OSError("Invalid report staging file")
            os.link(f.name, path)
        fd = os.open(dest, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    if path.is_symlink() or pt.ir.digest(path) != key:
        raise ValueError("Damaged report")
    return path


def export(folder):
    summary, recipe, records = verify(folder)
    folder = folder.resolve()
    if folder.is_relative_to(pt.ROOT / "data"):
        raise ValueError("Keep synthetic outputs outside the live store")
    dest = folder / summary["recipe"] / "reports"
    if dest.is_symlink():
        raise ValueError("Unexpected output link")
    dest.mkdir(exist_ok=True)
    png = plot(summary)
    files = {
        "recovery.png": png,
        "trials.csv": table(records),
        "summary.json": pt.pack(summary),
        "recipe.json": pt.pack(recipe),
        "records.json": pt.pack(records),
        "report.json": pt.pack(
            dict(
                label=pt.LABEL,
                script_sha256=pt.ir.digest(Path(__file__)),
                matplotlib=version("matplotlib"),
            )
        ),
    }
    files["sha256.json"] = pt.pack(
        {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, raw in files.items():
            z.writestr(zipfile.ZipInfo(name), raw, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(out) as z:
        if z.testzip():
            raise ValueError("Damaged trial export")
    return publish(dest, png, ".png"), publish(dest, out.getvalue(), ".zip")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=pt.ROOT / "results/paired")
    for path in export(parser.parse_args().folder):
        print(path)
