"""Offline development benchmark only. Never submit synthetic data to the worker."""

import argparse  # noqa: I001
import hashlib
import json
import os
import platform
import time
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile

# batman's OpenMP probe imports distutils, provided by setuptools on Python 3.12.
import setuptools as _setuptools  # noqa: F401
import batman
import numpy as np
from astropy.constants import R_sun
from astropy.io import fits

from exoseeker import science
from exoseeker.pipeline import CONTROLS

SEED = 20261219
RATIOS = (0.010, 0.015, 0.025, 0.040, 0.065)
GRID = {**science.GRID, "low_d": 1.0, "hours": [1, 2, 3, 4, 5], "oversample": 5}
TIC = 100100827
CONTROL = CONTROLS[str(TIC)]
ROOT = Path(__file__).resolve().parents[1]
LABEL = "SYNTHETIC INJECTIONS ON REAL WASP-18 PHOTOMETRY · DEVELOPMENT ONLY"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_observation(path, sector):
    product, expected = next(
        pair for pair in CONTROL["products"].items() if f"-s{sector:04d}-" in pair[0]
    )
    if digest(path) != expected:
        raise ValueError(f"Expected checksum-pinned sector {sector} product")
    meta = science.validate(path, TIC, sector)
    t, flux, err, cadence = science.raw(path)
    known = CONTROL["reference"]
    # Both transit and approximate occultation, using a circular ephemeris.
    half = known["period_d"] / 2
    dt = t - (known["epoch_bjd_tdb"] - 2457000)
    keep = np.abs((dt + half / 2) % half - half / 2) > 0.75 * known["duration_h"] / 24
    meta.update(
        product=product,
        sha256=expected,
        logg_cgs=fits.getval(path, "LOGG", ext=0),
        quality_selected=len(t),
        post_mask=int(keep.sum()),
    )
    return meta, (t[keep], flux[keep], err[keep], cadence)


def draw(rng, k, meta):
    period = float(np.exp(rng.uniform(np.log(2), np.log(8))))
    impact = rng.uniform(0, 0.8)
    # Kepler's law with GM = g R^2, neglecting planet mass.
    g = 10 ** meta["logg_cgs"] / 100
    a = (g * (period * 86400) ** 2 / (4 * np.pi**2 * meta["RADIUS"] * R_sun.value)) ** (
        1 / 3
    )
    inc = np.arccos(impact / a)
    chord = np.sqrt((1 + k) ** 2 - impact**2)
    duration = period / np.pi * np.arcsin(chord / (a * np.sin(inc)))
    return {
        "period_d": period,
        "epoch_btjd": meta["TSTART"] + rng.uniform(0, period),
        "radius_ratio": k,
        "impact": impact,
        "a_over_r": a,
        "inclination_deg": np.degrees(inc),
        "duration_d": duration,
    }


def inject(data, truth):
    t, flux, err, cadence = data
    p = batman.TransitParams()
    p.t0, p.per, p.rp = truth["epoch_btjd"], truth["period_d"], truth["radius_ratio"]
    p.a, p.inc = truth["a_over_r"], truth["inclination_deg"]
    p.ecc, p.w = 0.0, 90.0
    p.limb_dark, p.u = "quadratic", [0.3, 0.2]
    model = batman.TransitModel(
        p, t, exp_time=cadence, supersample_factor=7, nthreads=1
    )
    relative = model.light_curve(p)
    return science.detrend(t, flux * relative, err * relative, cadence), relative


def strongest(curve):
    peak = science.search(curve["t"], curve["y"], curve["e"], GRID)
    return {k: float(v) for k, v in peak.items() if np.ndim(v) == 0}


def score(t, truth, peak, cadence):
    p, epoch, d = truth["period_d"], truth["epoch_btjd"], truth["duration_d"]
    cycles = np.unique(np.rint((t - epoch) / p))
    observed = []
    for mid in epoch + cycles * p:
        dt = t - mid
        if (
            np.count_nonzero(abs(dt) < d / 2) * cadence >= d / 2
            and np.any((-d < dt) & (dt < -d / 2))
            and np.any((d / 2 < dt) & (dt < d))
        ):
            observed.append(mid)
    measured = peak["period_d"]
    ratio = measured / p
    matches = abs(ratio - 1) <= 0.002
    alias = next((h for h in (0.5, 2) if abs(ratio / h - 1) <= 0.002), None)
    offsets = []
    if observed:
        offset = round((observed[0] - peak["transit_time"]) / measured)
        span = round((observed[-1] - observed[0]) / p)
        offsets = [
            peak["transit_time"] + (offset + n) * measured - mid
            for n, mid in ((0, observed[0]), (span, observed[-1]))
        ]
    return {
        "observable": len(observed),
        "offsets_d": offsets,
        "period_alias": alias,
        "match": bool(
            matches and len(observed) >= 3 and max(map(abs, offsets)) <= d / 2
        ),
    }


def arms(curves):
    return {"s2": curves[0], "s3": curves[1], "joint": science.combine(curves)}


def run(paths):
    started = time.perf_counter()
    meta, data = zip(*(read_observation(path, i) for i, path in enumerate(paths, 2)))
    rng = np.random.default_rng(SEED)
    trials = [draw(rng, k, meta[0]) for k in RATIOS]
    baseline = arms([science.detrend(*obs) for obs in data])
    clean = {name: strongest(c) for name, c in baseline.items()}
    for trial in trials:
        curves, models = zip(*(inject(obs, trial) for obs in data))
        rel = np.concatenate(models)
        inside = rel < 1
        records = {}
        for key, curve in arms(curves).items():
            peak = strongest(curve)
            check = score(curve["t"], trial, peak, meta[0]["TIMEDEL"])
            confounded = score(curve["t"], trial, clean[key], meta[0]["TIMEDEL"])[
                "match"
            ]
            records[key] = dict(
                peak=peak,
                **check,
                confounded=confounded,
                recovered=check["match"] and not confounded,
            )
        y0 = baseline["joint"]["y"]
        y1 = np.concatenate([c["y"] for c in curves])
        trial.update(
            sampled_max_depth_ppm=float((1 - rel.min()) * 1e6),
            mean_depth_retained=float(
                np.mean((1 - y1 / y0)[inside]) / np.mean(1 - rel[inside])
            ),
            arms=records,
            union=records["s2"]["recovered"] or records["s3"]["recovered"],
            joint=records["joint"]["recovered"],
        )
    return {
        "label": LABEL,
        "completed": datetime.now(UTC).isoformat(),
        "elapsed_s": time.perf_counter() - started,
        "seed": SEED,
        "grid": GRID,
        "preprocessing": science.PREP,
        "inputs": meta,
        "known": CONTROL["reference"],
        "uninjected_peaks": clean,
        "trials": trials,
        "python": platform.python_version(),
        "packages": {
            pkg: version(pkg)
            for pkg in ("astropy", "scipy", "numpy", "batman-package", "setuptools")
        },
        "sha256": {
            p.name: digest(p)
            for p in (Path(__file__), Path(science.__file__), ROOT / "uv.lock")
        },
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--objects",
        type=Path,
        default=ROOT / "data" / "objects",
        help="Content-addressed FITS directory created by the validation worker",
    )
    cli.add_argument(
        "--fits",
        type=Path,
        nargs=2,
        metavar=("SECTOR2", "SECTOR3"),
        help="Explicit paths to the same two checksum-pinned files",
    )
    args = cli.parse_args()
    paths = args.fits or [
        args.objects / digest for name, digest in sorted(CONTROL["products"].items())
    ]
    print(LABEL, flush=True)
    result = run(paths)
    folder = ROOT / "results" / "injections"
    folder.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(result, allow_nan=False, indent=2, sort_keys=True)
    with NamedTemporaryFile("w", dir=folder, delete=False) as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
    target = folder / (Path(f.name).name + ".json")
    os.replace(f.name, target)
    print(target)
    print("Radius ratio   Period (d)   Union   Joint")
    for t in result["trials"]:
        print(
            f"{t['radius_ratio']:12.3f} {t['period_d']:12.5f} {t['union']!s:>7} {t['joint']!s:>7}"
        )


if __name__ == "__main__":
    main()
