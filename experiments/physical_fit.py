"""Offline circular fits for the two real, pinned planet controls only."""

import argparse
import hashlib
import json
import os
import platform
import re
import sqlite3
import time
from contextlib import closing
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile

# Python 3.12 requires setuptools' bundled distutils before BATMAN imports.
import setuptools as _setuptools  # noqa: F401

# isort: split
import batman
import numpy as np
from scipy.optimize import least_squares

from exoseeker import science

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "src/exoseeker/controls.json"
CASES = {100100827: [2, 3], 402026209: [2]}
CONFIG = dict(
    eccentricity=0.0,
    limb_darkening=[0.30, 0.20],
    subsamples=7,
    draws=256,
    seed=20261219,
    window_widths=2.0,
    shoulder_widths=0.9,
    minimum_per_shoulder=12,
    minimum_in_transit=12,
)
LIMITATIONS = [
    "Development controls selected for high signal. BLS initializes the fit and defines windows.",
    "Circular, fixed limb darkening. No dilution, timing variations or stellar activity model.",
    "Event bootstrap spread is conditional on detrending, sampling and the fixed model.",
    "No independent validation, calibrated confidence, candidate or novelty assessment.",
]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verified(store, key):
    if not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Invalid checkpoint digest")
    path = store / "objects" / key
    if path.is_symlink() or digest(path) != key:
        raise ValueError("Damaged checkpoint")
    return path


def load(store, tic):
    sectors = CASES[tic]
    control = json.loads(MANIFEST.read_bytes())[str(tic)]
    inputs = []
    cadences = []
    for sector in sectors:
        name, key = next(
            (n, h) for n, h in control["products"].items() if f"-s{sector:04d}-" in n
        )
        meta = science.validate(verified(store, key), tic, sector)
        inputs.append(dict(name=name, sector=sector, sha256=key))
        cadences.append(meta["TIMEDEL"])
    if len(set(cadences)) != 1:
        raise ValueError("Mixed cadences")
    with closing(
        sqlite3.connect(
            (store / "state.sqlite").resolve().as_uri() + "?mode=ro", uri=True
        )
    ) as db:
        rows = db.execute(
            """SELECT j.id,r.manifest,c.digest,b.digest,p.spec FROM runs r JOIN jobs j ON j.id=r.id
            JOIN dependencies d ON d.child=j.id AND d.position=1
            JOIN jobs c ON c.id=d.parent AND c.stage='combine' AND c.state='completed'
            JOIN dependencies a ON a.child=j.id AND a.position=0
            JOIN jobs b ON b.id=a.parent AND b.stage='compare' AND b.state='completed'
            JOIN dependencies f ON f.child=j.id AND f.position=2
            JOIN jobs p ON p.id=f.parent AND p.stage='search' AND p.state='completed'
            WHERE j.tic=? AND j.stage='report' AND j.state='completed'""",
            (tic,),
        ).fetchall()
    eligible = []
    for run, manifest, curve_hash, comparison_hash, spec in rows:
        m = json.loads(manifest)
        products = [
            {k: p[k] for k in ("name", "sector", "sha256")} for p in m["products"]
        ]
        if (
            m["sample"] == "development"
            and m["tic"] == tic
            and products == inputs
            and m["reference"] == control["reference"]
            and json.loads(spec)["config"] == science.GRID
        ):
            eligible.append((run, curve_hash, comparison_hash))
    if len(eligible) != 1:
        raise ValueError("Expected one pinned completed BLS control")
    run, curve_hash, comparison_hash = eligible[0]
    with np.load(verified(store, curve_hash), allow_pickle=False) as a:
        curve = dict(a)
    baseline = json.loads(verified(store, comparison_hash).read_bytes())
    if (
        baseline["sample"] != "development control"
        or sorted(set(curve["sector"])) != sectors
        or baseline["reference"] != control["reference"]
    ):
        raise ValueError("Unexpected BLS control")
    provenance = dict(
        algorithm="BATMAN",
        config=CONFIG,
        curve_sha256=curve_hash,
        bls_comparison_sha256=comparison_hash,
        cadence_d=cadences[0],
        code_sha256=digest(Path(__file__)),
        lock_sha256=digest(ROOT / "uv.lock"),
        science_sha256=digest(Path(science.__file__)),
        manifest_sha256=digest(MANIFEST),
        python=platform.python_version(),
        versions={
            name: version(name)
            for name in ("batman-package", "numpy", "scipy", "astropy")
        },
    )
    case = dict(
        schema="exoseeker.fit.v1",
        sample="development control",
        tic=tic,
        sectors=sectors,
        inputs=inputs,
        run_id=run,
        provenance=provenance,
        reference=control["reference"],
    )
    return case, curve, baseline["signal"]


def events(curve, bls):
    """Normalize each event by a line estimated from its two shoulders."""
    t = curve["t"]
    y = curve["flux"]
    e = curve["e"] * curve["trend"]
    p = bls["period_d"]
    epoch = bls["epoch_bjd_tdb"] - 2457000
    epoch += round((np.mean(t) - epoch) / p) * p
    width = bls["duration_h"] / 24
    phase = (t - epoch + p / 2) % p - p / 2
    cycle = np.rint((t - epoch) / p).astype(int)
    blocks = []
    for n in np.unique(cycle):
        inside = (cycle == n) & (np.abs(phase) < CONFIG["window_widths"] * width)
        x = phase[inside] / width
        shoulder = np.abs(x) > CONFIG["shoulder_widths"]
        if (
            np.count_nonzero(np.abs(x) < 0.5) < CONFIG["minimum_in_transit"]
            or min(np.sum(shoulder & (x < 0)), np.sum(shoulder & (x > 0)))
            < CONFIG["minimum_per_shoulder"]
        ):
            continue
        slope, intercept = np.polyfit(
            x[shoulder], y[inside][shoulder], 1, w=1 / e[inside][shoulder]
        )
        trend = slope * x + intercept
        if not np.all(np.isfinite(trend) & (trend > 0)):
            raise ValueError("Invalid baseline")
        blocks.append(
            (
                t[inside] - epoch,
                y[inside] / trend,
                e[inside] / trend,
                np.full(len(x), len(blocks)),
            )
        )
    if len(blocks) < 5:
        raise ValueError("Too few complete event windows")
    return epoch, tuple(np.concatenate(col) for col in zip(*blocks, strict=True))


def parameters(x):
    p = batman.TransitParams()
    p.t0, p.per, p.rp, p.a, b2 = x
    p.inc = float(np.degrees(np.arccos(np.sqrt(b2) / p.a)))
    p.ecc = CONFIG["eccentricity"]
    p.w = 90.0
    p.u = CONFIG["limb_darkening"]
    p.limb_dark = "quadratic"
    return p


def model(x, t, cadence):
    n = CONFIG["subsamples"]
    params = parameters(x)
    # BATMAN includes endpoints. This width places samples at subinterval midpoints.
    m = batman.TransitModel(
        params,
        np.ascontiguousarray(t),
        supersample_factor=n,
        exp_time=cadence * (n - 1) / n,
        nthreads=1,
    )
    return m.light_curve(params)


def describe(x, epoch, cadence):
    dt, period, k, a, b2 = x
    duration = (
        24 * period / np.pi * np.arcsin(np.sqrt(((1 + k) ** 2 - b2) / (a * a - b2)))
    )
    return dict(
        period_d=float(period),
        epoch_bjd_tdb=float(epoch + dt + 2457000),
        duration_h=float(duration),
        depth_percent=float((1 - model(x, np.array([dt]), cadence)[0]) * 100),
        radius_ratio=float(k),
        a_over_r_star=float(a),
        impact_parameter=float(np.sqrt(b2)),
    )


def binned(hours, y, fit, err):
    _, ix = np.unique(np.floor(hours * 30), return_inverse=True)
    weights = 1 / err**2

    def mean(x):
        return np.bincount(ix, weights * x) / np.bincount(ix, weights)

    flux, pred = mean(y), mean(fit)
    return dict(
        hours=mean(hours).tolist(),
        flux=flux.tolist(),
        model=pred.tolist(),
        residual_ppm=((flux - pred) * 1e6).tolist(),
    )


def fit(case, curve, baseline):
    start = time.perf_counter()
    epoch, (t, y, e, block) = events(curve, baseline)
    n = int(block.max()) + 1
    cadence = case["provenance"]["cadence_d"]
    period = baseline["period_d"]
    k = np.sqrt(baseline["depth_percent"] / 100)
    a = (1 + k) / np.sin(np.pi * baseline["duration_h"] / 24 / period)
    initial = [0.0, period, k, a, 0.16]
    bounds = (
        [-0.02, period - 0.001, 0.02, 2.0, 0.0],
        [0.02, period + 0.001, 0.3, 15.0, 1.0],
    )

    def solve(x, weights):
        return least_squares(
            lambda v: (model(v, t, cadence) - y) * weights / e,
            x,
            x_scale="jac",
            bounds=bounds,
            max_nfev=50,
            ftol=1e-7,
        )

    solution = solve(initial, 1)
    if not solution.success:
        raise RuntimeError(solution.message)
    x = solution.x
    signal = describe(x, epoch, cadence)
    pred = model(x, t, cadence)
    hours = ((t - x[0] + x[1] / 2) % x[1] - x[1] / 2) * 24
    rng = np.random.default_rng(CONFIG["seed"])
    draws = []
    at_boundary = 0
    for _ in range(CONFIG["draws"]):
        freq = np.bincount(rng.integers(n, size=n), minlength=n)
        rep = solve(x, np.sqrt(freq[block]))
        if rep.success and np.count_nonzero(freq) >= 3:
            draws.append(describe(rep.x, epoch, cadence))
            at_boundary += int(rep.x[-1] < 1e-5)
    if len(draws) < 0.9 * CONFIG["draws"]:
        raise RuntimeError("Too few valid bootstrap fits")
    quantiles = {
        key: np.percentile([r[key] for r in draws], [16, 50, 84]).tolist()
        for key in signal
    }
    return dict(
        **case,
        signal=signal | dict(sampled_events=n, points=len(t)),
        limitations=LIMITATIONS,
        residual_rms_ppm=float(np.sqrt(np.mean((y - pred) ** 2)) * 1e6),
        plot=binned(hours, y, pred, e),
        bootstrap=dict(
            seed=CONFIG["seed"],
            requested=CONFIG["draws"],
            accepted=len(draws),
            near_central=at_boundary,
            percentiles=quantiles,
            draws=draws,
        ),
        completed_utc=datetime.now(UTC).isoformat(),
        elapsed_s=time.perf_counter() - start,
    )


def content_digest(report):
    """Checksum the canonical report before adding the checksum field."""
    return hashlib.sha256(
        json.dumps(report, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def run(store, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for tic in CASES:
        case, curve, bls = load(store, tic)
        target = folder / f"{tic}.json"
        if target.exists():
            if target.is_symlink():
                raise ValueError("Symlink at output location")
            old = json.loads(target.read_bytes())
            checksum = old.pop("content_sha256", None)
            if checksum != content_digest(old):
                raise ValueError("Damaged physical fit report")
            if (
                all(old[k] == v for k, v in case.items())
                and old.get("signal")
                and old.get("bootstrap")
            ):
                print("cached", target)
                continue
            raise FileExistsError(
                "Archive the previous result or use a fresh output directory"
            )
        report = fit(case, curve, bls)
        report["content_sha256"] = content_digest(report)
        payload = json.dumps(report, sort_keys=True, allow_nan=False).encode()
        with NamedTemporaryFile(dir=folder) as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
            if Path(f.name).read_bytes() != payload:
                raise OSError("Fit output failed verification")
            os.link(f.name, target)
            fd = os.open(folder, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        print(target, report["signal"], report["elapsed_s"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "data")
    parser.add_argument("--output", type=Path, default=ROOT / "results/fits")
    args = parser.parse_args()
    run(args.root, args.output)
