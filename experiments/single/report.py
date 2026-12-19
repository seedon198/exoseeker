"""Render the fixed detector output after scoring. No new searches or requests."""

import csv
import io
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from . import score, search
from .files import CFG, OUTPUT, PRODUCT, identity, load, publish, read, save, sha

INK = "#172d47"
TEAL = "#00796d"
ORANGE = "#ad4f13"
GREY = "#617787"


def chart(measured, scored):
    top = measured["primary"]["peaks"][0]
    t, y, e, _ = search.science.raw(
        OUTPUT / CFG["product"], dict(flux=CFG["primary"], quality=CFG["quality"])
    )
    figure = Figure(figsize=(11.8, 8), facecolor="white")
    FigureCanvasAgg(figure)
    figure.text(
        0.085,
        0.951,
        "TOI-2180 b    /    Single-event control",
        color=INK,
        weight="bold",
        size=19,
    )
    figure.text(
        0.085,
        0.91,
        f"TIC {CFG['tic']}   ·   Sector {CFG['sector']}   ·   {len(t):,} accepted PDCSAP cadences   ·   120 s sampling",
        color=GREY,
        size=11,
    )
    figure.text(
        0.965, 0.951, "ExoSeeker", color=TEAL, size=14, weight="bold", ha="right"
    )

    full = figure.add_axes([0.085, 0.655, 0.88, 0.188])
    close = figure.add_axes([0.085, 0.307, 0.88, 0.207])
    for ax in [full, close]:
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["bottom", "left"]].set_color("#a0b8c0")
        ax.grid(axis="y", color="#deebef")
        ax.set_axisbelow(True)
        ax.tick_params(colors=GREY, labelsize=9)
    full.set_title(
        "A     Full sector     /     Numbers indicate non-overlapping dip ranks",
        loc="left",
        size=11,
        weight="bold",
        color=INK,
        pad=9,
    )
    full.scatter(
        t, (y / np.median(y) - 1) * 100, s=1, color="#395d78", alpha=0.44, linewidth=0
    )
    for i, p in enumerate(measured["primary"]["peaks"], 1):
        color = TEAL if i == 1 else ORANGE
        full.text(
            p["btjd"],
            0.96,
            str(i),
            transform=full.get_xaxis_transform(),
            ha="center",
            va="top",
            weight="bold",
            color=color,
        )
        full.axvspan(
            p["btjd"] - p["duration_h"] / 48,
            p["btjd"] + p["duration_h"] / 48,
            color=color,
            alpha=0.1,
        )
    full.set_xlim(t.min() - 0.35, t.max() + 0.35)
    full.margins(y=0.19)
    full.set_ylabel("From median (%)", color=INK)
    full.set_xlabel("Time (BJD TDB − 2,457,000)", color=INK)

    dt = (t - top["btjd"]) * 24
    w = top["duration_h"]
    near, far = CFG["flank"]
    mask = (dt >= -far * w) & (dt < far * w)
    flanks = [(-far * w, -near * w), (near * w, far * w)]

    def mean(a, b):
        idx = (dt >= a) & (dt < b)
        if not np.any(idx):
            return None
        return np.average([dt[idx], y[idx]], axis=1, weights=e[idx] ** -2)

    (ta, fa), (tb, fb) = [mean(*pair) for pair in flanks]

    def baseline(x):
        return fa + (fb - fa) * (x - ta) / (tb - ta)

    def relative(x, v):
        return (v / baseline(x) - 1) * 100

    close.scatter(
        dt[mask],
        relative(dt[mask], y[mask]),
        s=3,
        alpha=0.55,
        color="#b2c3d4",
        linewidth=0,
    )
    for a, b in flanks:
        close.axvspan(a, b, color=TEAL, alpha=0.09)
    bins = [mean(a, a + 1 / 3) for a in np.arange(-far * w, far * w, 1 / 3)]
    x, v = np.asarray([m for m in bins if m is not None]).T
    close.scatter(
        x, relative(x, v), s=11, color=INK, linewidth=0, label="20 min weighted means"
    )
    close.plot(
        [-far * w, -w / 2, -w / 2, w / 2, w / 2, far * w],
        [0, 0, -top["depth_percent"], -top["depth_percent"], 0, 0],
        lw=1.7,
        color=TEAL,
        label=f"{w} h box",
    )
    close.set_xlim(-far * w, far * w)
    close.set_ylabel("From flank line (%)", color=INK)
    close.set_xlabel("Hours from the selected center", color=INK)
    close.legend(loc="lower left", fontsize=8, frameon=False)
    hit = scored["primary"]["primary_success"]
    status = "reference recovered" if hit else "reference missed"
    close.set_title(
        f"B     Rank 1     /     {status}     ·     center {top['btjd'] + 2457000:.6f} BJD TDB     ·     depth {top['depth_percent']:.4f}%",
        loc="left",
        size=11,
        color=INK,
        weight="bold",
        pad=9,
    )

    window = figure.add_axes([0.085, 0.132, 0.88, 0.041])
    window.set_title(
        "C     Repeat test     /     Fixed geometry and 10 min period grid",
        loc="left",
        color=INK,
        size=11,
        weight="bold",
        pad=9,
    )
    labels = dict(
        all_failed="No matching repeat",
        untested="No supported repeat",
        mixed="Mixed",
        all_matched="Matched",
    )
    m = measured["primary"]["recurrence"]
    for band in m["spans"]:
        left = band["first_min"] / 1440
        right = (band["last_min"] + m["step_min"]) / 1440
        window.axvspan(
            left, right, color=ORANGE if band["kind"] == "all_failed" else INK
        )
        if right - left > 8:
            window.text(
                (left + right) / 2,
                0.5,
                labels[band["kind"]],
                color="white",
                ha="center",
                va="center",
                size=9,
                weight="bold",
            )
    window.set_yticks([])
    window.set_xlim(0, CFG["repeat_max_d"])
    window.spines[:].set_visible(False)
    window.tick_params(colors=GREY, labelsize=9)
    window.set_xlabel("Trial period (days)", color=INK)
    figure.text(
        0.085,
        0.027,
        "A single event supplies no period estimate. Window exclusions assume similar depth, strict timing and perfect detection.",
        color=GREY,
        size=10,
    )
    out = io.BytesIO()
    figure.savefig(out, format="png", dpi=150)
    return out.getvalue()


def report():
    signed = score.evaluate()
    measurement = OUTPUT / f"blind-{identity(search.recipe())}.json"
    read(OUTPUT / CFG["product"], PRODUCT, CFG["bytes"])
    scored, measured = load(signed), load(measurement)
    if scored["recipe"]["blind"] != sha(measurement):
        raise ValueError("Inconsistent detector result")
    config = dict(
        analysis=sha(signed),
        plotter=sha(Path(__file__)),
        matplotlib=matplotlib.__version__,
    )
    label = identity(config)[:16]
    manifest = OUTPUT / f"exports-{label}.json"
    if manifest.exists():
        files = load(manifest)["files"]
        if all(
            files.get(f"{name}-{label}.{ext}") == sha(OUTPUT / f"{name}-{label}.{ext}")
            for name, ext in [("diagnostic", "png"), ("events", "csv")]
        ):
            return manifest
        raise ValueError("Check previous evidence integrity")
    table = io.StringIO(newline="")
    writer = csv.writer(table)
    writer.writerow(
        [
            "flux",
            "rank",
            "BJD_TDB",
            "box_hours",
            "depth_percent",
            "formal_score",
            "left_n",
            "center_n",
            "right_n",
            "reference_agreement",
        ]
    )
    for arm in ("primary", "sensitivity"):
        for rank, event in enumerate(measured[arm]["peaks"], 1):
            writer.writerow(
                [
                    CFG[arm],
                    rank,
                    event["btjd"] + 2457000,
                    event["duration_h"],
                    event["depth_percent"],
                    event["score"],
                    *event["counts"],
                    rank in scored[arm]["matching_ranks"],
                ]
            )
    png = OUTPUT / f"diagnostic-{label}.png"
    events = OUTPUT / f"events-{label}.csv"
    publish(png, chart(measured, scored))
    publish(events, table.getvalue().encode())
    save(manifest, dict(recipe=config, files={p.name: sha(p) for p in (png, events)}))
    return manifest


if __name__ == "__main__":
    print(report())
