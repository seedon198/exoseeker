"""Offline TLS comparison on five pinned developmental TESS runs only."""

import argparse
import hashlib
import json
import os
import platform
import re
import sqlite3
import time
import warnings
from contextlib import closing
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from exoseeker import science

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "src/exoseeker/controls.json"
SCHEMA = "exoseeker.tls.v1"
CASES = (
    (100100827, (2,)),
    (402026209, (2,)),
    (9054370, (2,)),
    (8989778, (2,)),
    (100100827, (2, 3)),
)
# The nominal density sets period-grid sampling, not an inferred host prior.
# At 1 R_sun and 1 M_sun, TLS's built-in cutoff would omit P < ~0.60 d.
OPTIONS = dict(
    backend="fused-pl",
    use_threads=1,
    show_progress_bar=False,
    verbose=False,
    period_min=0.5,
    period_max=8.0,
    n_transits_min=3,
    oversampling_factor=10,
    R_star=0.8,
    M_star=1.0,
    R_star_min=0.13,
    R_star_max=3.5,
    M_star_min=0.1,
    M_star_max=2.0,
    duration_grid_step=1.1,
    transit_depth_min=1e-5,
    SDE_detrend="median",
    transit_template="default",
    limb_dark="quadratic",
    u=[0.4804, 0.1867],
    T0_fit_margin=0.01,
)
LIMITATIONS = [
    "Selected development hosts only. Shared photometry and detrending with BLS.",
    "Strongest template peak. SDE and peak half-width lack calibrated probability coverage.",
    "Fixed limb darkening and duration grid. No pixel vetting or physical fit.",
    "Incomplete catalog checks. No novelty, confirmation or false-positive rate inferred.",
]


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def encode(obj):
    return json.dumps(
        obj, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def checked(objects, key):
    if not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("Invalid object digest")
    path = objects / key
    if path.is_symlink() or not path.is_file() or digest(path) != key:
        raise ValueError(f"Missing or damaged object {key}")
    return path


def load_case(store, tic, sectors):
    """Bind both algorithms to exactly the same verified combined samples."""
    if (tic, tuple(sectors)) not in CASES:
        raise ValueError("Outside development scope")
    control = json.loads(MANIFEST.read_bytes())[str(tic)]
    inputs = []
    for sector in sectors:
        name, key = next(
            (n, h) for n, h in control["products"].items() if f"-s{sector:04d}-" in n
        )
        science.validate(checked(store / "objects", key), tic, sector)
        inputs.append(dict(name=name, sha256=key, sector=sector))
    uri = (store / "state.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        rows = db.execute(
            """SELECT r.id,r.manifest,c.digest,b.digest,p.spec
            FROM runs r
            JOIN jobs j ON j.id=r.id AND j.state='completed' AND j.stage='report'
            JOIN dependencies cd ON cd.child=j.id AND cd.position=1
            JOIN jobs c ON c.id=cd.parent AND c.stage='combine' AND c.state='completed'
            JOIN dependencies bd ON bd.child=j.id AND bd.position=0
            JOIN jobs b ON b.id=bd.parent AND b.stage='compare' AND b.state='completed'
            JOIN dependencies pd ON pd.child=j.id AND pd.position=2
            JOIN jobs p ON p.id=pd.parent AND p.stage='search' AND p.state='completed'
            WHERE j.tic=?""",
            (tic,),
        ).fetchall()
    matches = []
    for run, manifest, curve_hash, comparison_hash, spec in rows:
        m = json.loads(manifest)
        products = [
            {k: entry[k] for k in ("name", "sha256", "sector")}
            for entry in m["products"]
        ]
        if (
            m["sample"] == "development"
            and m["tic"] == tic
            and products == inputs
            and m["reference"] == control["reference"]
            and json.loads(spec)["config"] == science.GRID
        ):
            matches.append((run, curve_hash, comparison_hash))
    if len(matches) != 1:
        raise ValueError(
            f"Expected one completed matching BLS control run, found {len(matches)}"
        )
    run, curve_hash, comparison_hash = matches[0]
    with np.load(checked(store / "objects", curve_hash), allow_pickle=False) as a:
        if sorted(set(a["sector"])) != list(sectors):
            raise ValueError("Unexpected sector content")
        curve = tuple(a[k] for k in ("t", "y", "e"))
    if any(
        x.shape != curve[0].shape
        or x.ndim != 1
        or not np.isfinite(x).all()
        or np.any(x <= 0)
        for x in curve
    ) or np.any(np.diff(curve[0]) <= 0):
        raise ValueError("Bad time, flux or uncertainty")
    baseline = json.loads(checked(store / "objects", comparison_hash).read_bytes())
    if (
        baseline["sample"] != "development control"
        or baseline["reference"] != control["reference"]
        or baseline["signal"]["points"] != len(curve[0])
    ):
        raise ValueError("BLS comparison mismatch")
    case = dict(
        schema=SCHEMA,
        sample="development control",
        run_id=run,
        tic=tic,
        sectors=list(sectors),
        inputs=inputs,
        reference=control["reference"],
    )
    provenance = dict(
        algorithm="Transit Least Squares",
        config=OPTIONS,
        period_search_order="ascending",
        curve_sha256=curve_hash,
        bls_comparison_sha256=comparison_hash,
        code_sha256=digest(Path(__file__)),
        science_sha256=digest(Path(science.__file__)),
        lock_sha256=digest(Path(__file__).with_name("uv.lock")),
        manifest_sha256=digest(MANIFEST),
        versions={
            p: version(p)
            for p in (
                "transitleastsquares",
                "numba",
                "llvmlite",
                "numpy",
                "scipy",
                "astropy",
            )
        },
        python=platform.python_version(),
        platform=platform.platform(),
        reference_tolerances=science.CHECK,
    )
    if provenance["versions"]["transitleastsquares"] != "2.3.0":
        raise RuntimeError("Use the isolated locked TLS environment")
    return case, provenance, curve, baseline["signal"]


def summarize(result, t):
    """Convert TLS relative in-transit flux and BTJD to ExoSeeker units."""
    p, epoch, width, level, sde = map(
        float, (result.period, result.T0, result.duration, result.depth, result.SDE)
    )
    if not (
        np.isfinite([p, epoch, width, level, sde]).all()
        and OPTIONS["period_min"] <= p <= OPTIONS["period_max"]
        and 0 < width < p
        and 0 < level < 1
    ):
        raise ValueError("No valid TLS peak")
    residual = (t - epoch + p / 2) % p - p / 2
    in_transit = np.abs(residual) < width / 2
    _, counts = np.unique(np.rint((t[in_transit] - epoch) / p), return_counts=True)
    uncertainty = float(result.period_uncertainty)
    return dict(
        period_d=p,
        epoch_bjd_tdb=epoch + 2457000,
        duration_h=width * 24,
        depth_percent=(1 - level) * 100,
        sde=sde,
        period_uncertainty_d=uncertainty
        if np.isfinite(uncertainty) and uncertainty > 0
        else None,
        sampled_events=int(np.count_nonzero(counts >= 3)),
        points=len(t),
        baseline_d=float(np.ptp(t)),
    )


def evaluate(signal, reference, baseline):
    # Reuse the reference rule. The comparison uses only the length of the event sequence.
    audit = science.compare(
        signal | {"sampled_events": range(signal["sampled_events"])}, reference
    )
    p = baseline["period_d"]
    dt = signal["epoch_bjd_tdb"] - baseline["epoch_bjd_tdb"]
    return {
        k: audit[k] for k in ("residuals", "outcome", "nearest_period_ratio", "novelty")
    } | dict(
        bls_period_d=p,
        bls_epoch_bjd_tdb=baseline["epoch_bjd_tdb"],
        bls_period_delta_s=(signal["period_d"] - p) * 86400,
        bls_epoch_delta_min=((dt + p / 2) % p - p / 2) * 1440,
    )


def measure(case, provenance, curve, baseline):
    from transitleastsquares import tls_constants, transitleastsquares

    order = tls_constants.PERIODS_SEARCH_ORDER
    start = time.perf_counter()
    try:
        tls_constants.PERIODS_SEARCH_ORDER = provenance["period_search_order"]
        with warnings.catch_warnings(record=True) as notices:
            warnings.simplefilter("always")
            model = transitleastsquares(*curve, verbose=False)
            if not np.array_equal(model.t, curve[0]) or not np.array_equal(
                model.y, curve[1]
            ):
                raise ValueError("TLS changed input samples")
            result = model.power(**OPTIONS)
    finally:
        tls_constants.PERIODS_SEARCH_ORDER = order
    signal = summarize(result, curve[0])
    return dict(
        **case,
        provenance=provenance,
        signal=signal,
        comparison=evaluate(signal, case["reference"], baseline),
        limitations=LIMITATIONS,
        warnings=[str(w.message) for w in notices],
        grid=dict(
            min_d=float(np.min(result.periods)),
            max_d=float(np.max(result.periods)),
            periods=len(result.periods),
        ),
        elapsed_s=time.perf_counter() - start,
        completed_utc=datetime.now(UTC).isoformat(),
    )


def publish(folder, report):
    blob = encode(report)
    key = hashlib.sha256(blob).hexdigest()
    target = folder / f"{key}.json"
    with NamedTemporaryFile(dir=folder) as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
        if digest(Path(f.name)) != key:
            raise OSError("Temporary TLS report failed verification")
        os.link(f.name, target)
        fd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    if digest(target) != key:
        raise OSError("TLS report failed verification")
    return target


def previous(folder, case, provenance):
    for path in folder.glob("*.json"):
        if path.is_symlink() or digest(path) != path.stem:
            raise ValueError(f"Damaged TLS report {path.name}")
        report = json.loads(path.read_bytes())
        if report["provenance"] == provenance and all(
            report[k] == v for k, v in case.items()
        ):
            return path
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "data")
    args = parser.parse_args()
    target = ROOT / "results/tls"
    target.mkdir(parents=True, exist_ok=True)
    for tic, sectors in CASES:
        case, meta, curve, baseline = load_case(args.root, tic, sectors)
        path = previous(target, case, meta)
        if path:
            print(tic, sectors, "cached", path, flush=True)
            continue
        record = measure(case, meta, curve, baseline)
        path = publish(target, record)
        print(
            tic,
            sectors,
            path,
            record["signal"],
            record["comparison"],
            record["elapsed_s"],
            flush=True,
        )


if __name__ == "__main__":
    main()
