"""Deterministic development evidence bundles, separated from the live database."""

import html
import io
import json
import zipfile

import numpy as np
from matplotlib.figure import Figure

from .store import encode


def bundle(path, comparison, curve, peak, provenance):
    r = comparison["reference"]
    s = comparison["signal"]
    t, y = curve["t"], curve["y"]
    p = s["period_d"]
    phase = ((t - (s["epoch_bjd_tdb"] - 2457000) + p / 2) % p - p / 2) * 24
    fig = Figure(figsize=(10, 10), layout="constrained")
    fig.suptitle(
        f"{r['name']}   /   DEVELOPMENT CONTROL\n{comparison['outcome']}    •    BLS {p:.7f} d"
    )
    axes = fig.subplots(4, 1)
    for ax, x, z, lab, unit in [
        (axes[0], t, curve["flux"], "BTJD", "PDCSAP (e⁻/s)"),
        (axes[1], t, y, "BTJD", "Relative flux"),
        (axes[2], phase, y, "Hours from centre", "Relative flux"),
    ]:
        ax.scatter(x, z, s=1, color="#126d86", alpha=0.4, rasterized=True)
        ax.set(xlabel=lab, ylabel=unit)
    half = s["duration_h"] / 2
    axes[2].set_xlim(-min(4 * half, p * 12), min(4 * half, p * 12))
    axes[2].plot(
        [-half, -half, half, half],
        [1, 1 - s["depth_percent"] / 100, 1 - s["depth_percent"] / 100, 1],
        color="#bd5012",
        label="Box depth at unity",
    )
    axes[2].legend()
    axes[3].plot(peak["period"], peak["power"], color="#126d86", linewidth=0.7)
    axes[3].set(xlabel="Period (days)", ylabel="BLS likelihood power")
    text = f"""# {r["name"]} | Development control

{comparison["outcome"]}. No novelty assessment or confirmation.
Weighted BLS after quality filtering and median division of SPOC PDCSAP.
Period {p:.8f} d, epoch {s["epoch_bjd_tdb"]:.7f} BJD TDB,
depth {s["depth_percent"]:.5f}%, box width {s["duration_h"]:.3f} h.
{len(s["sampled_events"])} sampled windows. Flags {s["flags"]}.

Formal white-noise diagnostics ignore red noise, selection and parameter covariance.
No astrophysical model fit, calibrated significance, pixel vetting or complete catalog check.
Inspect individual windows, aliases and nearby sources before interpretation.
See result.json, provenance.json, lightcurve.csv and periodogram.csv for details.
Reference {r["source"]}
"""
    with zipfile.ZipFile(path, "w") as out:

        def put(name, b):
            out.writestr(zipfile.ZipInfo(name), b, compress_type=zipfile.ZIP_DEFLATED)

        put("result.json", encode(comparison))
        put("provenance.json", encode(provenance))
        put("report.md", text)
        put(
            "report.html",
            f'<!doctype html><meta charset="utf-8"><title>ExoSeeker control</title><pre>{html.escape(text)}</pre><img alt="BLS diagnostics" src="diagnostics.png">',
        )
        for kind, meta in [
            ("png", {}),
            ("pdf", {"CreationDate": None, "ModDate": None}),
        ]:
            b = io.BytesIO()
            fig.savefig(b, format=kind, dpi=125, metadata=meta)
            put("diagnostics." + kind, b.getvalue())
        for name, data, cols in [
            ("lightcurve", curve, ["t", "flux", "trend", "y", "e", "sector"]),
            ("periodogram", peak, ["period", "power"]),
        ]:
            b = io.StringIO()
            np.savetxt(
                b,
                np.column_stack([data[k] for k in cols]),
                delimiter=",",
                header=",".join(cols),
                comments="",
            )
            put(name + ".csv", b.getvalue())
    with zipfile.ZipFile(path) as z:
        if z.testzip() or json.loads(z.read("result.json")) != comparison:
            raise ValueError("Invalid report bundle")
