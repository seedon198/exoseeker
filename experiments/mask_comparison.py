"""Development control only. Compare two residual searches on the original five injections."""

import argparse
import hashlib
import json
import os
import platform
import time
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

from exoseeker import science

ROOT = Path(__file__).resolve().parents[1]
MIN_DONORS = 5
MAX_GAP = 1.5
# Canonical JSON of [trials, uninjected_peaks] from both archived masked runs.
ORIGINAL = "13ab97ceb132d5f61e04cc5dcc8649de927532fe82c918033b677a548d20bec0"


def checksum(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def subtract(curve, cadence, period):
    """Estimate the recurring phase-dependent flux from other orbits in this sector."""
    t, y = curve["t"], curve["y"]
    if not (
        len(t) > 1
        and np.all(np.diff(t) > 0)
        and np.isfinite(y).all()
        and period > MAX_GAP * cadence > 0
    ):
        raise ValueError("Unsupported cadence or phase series")
    cycles = int(np.ptp(t) / period)
    if cycles < MIN_DONORS:
        raise ValueError("Insufficient donor orbits")
    donors = np.full((cycles * 2, len(t)), np.nan)
    for row, k in enumerate(i for i in range(-cycles, cycles + 1) if i):
        query = t + k * period
        j = np.searchsorted(t, query).clip(1, len(t) - 1)
        span = t[j] - t[j - 1]
        inside = (query >= t[0]) & (query <= t[-1])
        exact = (query == t[j]) | (query == t[j - 1])
        keep = inside & (exact | (span <= MAX_GAP * cadence))
        donors[row, keep] = np.interp(query[keep], t, y)
    counts = np.sum(np.isfinite(donors), axis=0)
    if counts.min() < MIN_DONORS:
        raise ValueError("Insufficient donor orbits")
    template = np.nanmedian(donors, axis=0)
    # Conditional errors only. Template noise and covariance remain unmodeled.
    return curve | {"y": y - (template - 1)}, counts


def known_overlap(t, truth, cadence, known):
    """Count full-data observable centers inside the original known-event mask."""
    p, epoch, duration = truth["period_d"], truth["epoch_btjd"], truth["duration_d"]
    half = known["period_d"] / 2
    hits = 0
    for n in np.unique(np.rint((t - epoch) / p)):
        mid = epoch + n * p
        dt = t - mid
        if (
            np.count_nonzero(abs(dt) < duration / 2) * cadence >= duration / 2
            and np.any((-duration < dt) & (dt < -duration / 2))
            and np.any((duration / 2 < dt) & (dt < duration))
        ):
            delta = mid - (known["epoch_bjd_tdb"] - 2457000)
            if (
                abs((delta + half / 2) % half - half / 2)
                <= 0.75 * known["duration_h"] / 24
            ):
                hits += 1
    return hits


def validate_masked(report, settings, trials):
    for key, value in settings.items():
        if report.get(key) != value:
            raise ValueError("Masked experiment mismatch in " + key)
    if len(report["trials"]) != len(trials):
        raise ValueError("Different trial count")
    for original, replay in zip(report["trials"], trials, strict=True):
        if any(original.get(k) != v for k, v in replay.items()):
            raise ValueError("Different injection parameters")


def compute(objects, masked_path):
    if __package__:
        from . import injection_recovery as ir
    else:
        import injection_recovery as ir

    started = time.perf_counter()
    paths = [objects / d for _, d in sorted(ir.CONTROL["products"].items())]
    meta, masked = zip(
        *(ir.read_observation(path, s) for s, path in enumerate(paths, 2))
    )
    raw = [science.raw(p) for p in paths]
    cadence = meta[0]["TIMEDEL"]
    known = ir.CONTROL["reference"]
    rng = np.random.default_rng(ir.SEED)
    trials = [ir.draw(rng, k, meta[0]) for k in ir.RATIOS]
    settings = dict(
        inputs=list(meta),
        seed=ir.SEED,
        known=known,
        grid=ir.GRID,
        preprocessing=science.PREP,
        label=ir.LABEL,
        sha256={
            p.name: ir.digest(p)
            for p in (Path(ir.__file__), Path(science.__file__), ROOT / "uv.lock")
        },
        python=platform.python_version(),
        packages={
            pkg: version(pkg)
            for pkg in ("astropy", "scipy", "numpy", "batman-package", "setuptools")
        },
    )
    if masked_path:
        baseline = json.loads(masked_path.read_bytes())
        if checksum([baseline["trials"], baseline["uninjected_peaks"]]) != ORIGINAL:
            raise ValueError("Original masked results checksum mismatch")
    else:
        baseline = ir.run(paths)
    # Archived inputs are JSON lists. A fresh run uses tuples. Compare the
    # canonical forms, retaining both locks when only the app version changed.
    comparison_settings = json.loads(json.dumps(settings, allow_nan=False))
    baseline_lock = baseline["sha256"]["uv.lock"]
    if masked_path and baseline_lock != settings["sha256"]["uv.lock"]:
        lock = (ROOT / "uv.lock").read_bytes()
        earlier = lock.replace(
            b'name = "exoseeker"\nversion = "0.2.0"',
            b'name = "exoseeker"\nversion = "0.1.0"',
            1,
        )
        if hashlib.sha256(earlier).hexdigest() != baseline_lock:
            raise ValueError("Different environment in cached experiment")
        comparison_settings["sha256"]["uv.lock"] = baseline_lock
    validate_masked(
        json.loads(json.dumps(baseline, allow_nan=False)), comparison_settings, trials
    )
    mask_times = np.concatenate([obs[0] for obs in masked])
    start_template = time.perf_counter()

    def process(truth=None):
        corrected, models, donors = [], [], []
        for obs in raw:
            if truth is None:
                curve = science.detrend(*obs)
            else:
                # ir.inject multiplies both raw flux and errors before detrending.
                curve, model = ir.inject(obs, truth)
                models.append(model)
            result, counts = subtract(curve, obs[3], known["period_d"])
            corrected.append(result)
            donors.append(
                dict(
                    min=int(counts.min()),
                    median=float(np.median(counts)),
                    max=int(counts.max()),
                )
            )
        return ir.arms(corrected), models, donors

    clean, _, support = process()
    peaks = {key: ir.strongest(c) for key, c in clean.items()}
    paired = []
    for truth, old in zip(trials, baseline["trials"], strict=True):
        curves, models, _ = process(truth)
        joint = curves["joint"]
        t = joint["t"]
        overlaps = known_overlap(t, truth, cadence, known)
        results = {}
        for key, curve in curves.items():
            peak = ir.strongest(curve)
            check = ir.score(curve["t"], truth, peak, cadence)
            conflict = ir.score(curve["t"], truth, peaks[key], cadence)["match"]
            results[key] = dict(
                peak=peak,
                **check,
                confounded=conflict,
                recovered=check["match"] and not conflict,
            )
        rel = np.concatenate(models)
        depth_loss = 1 - joint["y"] / clean["joint"]["y"]
        inside = rel < 1
        common = inside & np.isin(t, mask_times)

        def retention(indices):
            return (
                float(np.mean(depth_loss[indices]) / np.mean(1 - rel[indices]))
                if indices.any()
                else None
            )

        paired.append(
            dict(
                overlapping_centers=overlaps,
                unmasked_injected_points=int(inside.sum()),
                masked_injected_points=int(common.sum()),
                masked=old,
                template=dict(
                    arms=results,
                    joint=results["joint"]["recovered"],
                    union=results["s2"]["recovered"] or results["s3"]["recovered"],
                    sampled_max_depth_ppm=float((1 - rel.min()) * 1e6),
                    mean_depth_retained=retention(inside),
                    common_depth_retained=retention(common),
                ),
            )
        )
        print(
            "Radius ratio",
            truth["radius_ratio"],
            "joint (mask, subtract)",
            old["joint"],
            results["joint"]["recovered"],
            flush=True,
        )
    return dict(
        **settings,
        comparison="masked vs leave-one-orbit-out median subtraction",
        script_sha256=ir.digest(Path(__file__)),
        manifest_sha256=ir.digest(ROOT / "src/exoseeker/controls.json"),
        platform=platform.platform(),
        completed=datetime.now(UTC).isoformat(),
        max_interpolation_cadences=MAX_GAP,
        minimum_donors=MIN_DONORS,
        donor_support=support,
        uninjected_peaks=dict(masked=baseline["uninjected_peaks"], template=peaks),
        paired=paired,
        paired_sha256=checksum(paired),
        mask_cache_sha256=ir.digest(masked_path) if masked_path else None,
        masked_lock_sha256=baseline_lock,
        masked_elapsed_s=baseline["elapsed_s"],
        template_elapsed_s=time.perf_counter() - start_template,
        elapsed_s=time.perf_counter() - started,
    )


def save(result, folder):
    folder.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(result, allow_nan=False, sort_keys=True, indent=2).encode()
    path = folder / (hashlib.sha256(payload).hexdigest() + ".json")
    with NamedTemporaryFile(dir=folder) as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
        if Path(f.name).read_bytes() != payload:
            raise OSError("Experiment serialization failed")
        os.link(f.name, path)
    return path


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--objects", type=Path, default=ROOT / "data/objects")
    cli.add_argument(
        "--masked", type=Path, help="Reuse a checksum-verified original masked run"
    )
    args = cli.parse_args()
    report = compute(args.objects, args.masked)
    print(save(report, ROOT / "results/mask-comparison"))
