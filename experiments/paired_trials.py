"""Offline, checkpointed paired trials. Synthetic development data stay outside the store."""

import argparse
import fcntl
import hashlib
import json
import math
import os
import platform
import shutil
import time
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

# Set before importing scientific libraries when running the CLI.
if __name__ == "__main__":
    for name in (
        "OPENBLAS_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "OMP_NUM_THREADS",
        "MKL_NUM_THREADS",
    ):
        os.environ[name] = "1"

import numpy as np
import psutil
from astropy.constants import R_sun
from astropy.io import fits

from exoseeker import science

if __package__:
    from . import injection_recovery as ir
    from . import mask_comparison as mc
else:
    import injection_recovery as ir
    import mask_comparison as mc

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "config/paired_trials.json"
CFG = json.loads(PLAN.read_bytes())
ARMS = ("masked", "subtracted")
LABEL = "Synthetic injections · development only"
LIMITS = [
    "Fixed photometry from two previously examined hosts. No held-out sample.",
    "Injections enter PDCSAP before local filtering. Upstream losses are unknown.",
    "The SNR cut is uncalibrated. Control triggers are not a false-positive rate.",
    "Coverage and template effects differ. No claim of method superiority.",
]


def pack(data):
    return json.dumps(
        data, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()


def digest(data):
    return hashlib.sha256(pack(data)).hexdigest()


def utc():
    return datetime.now(UTC).isoformat()


def load_inputs(objects):
    series = {}
    inputs = []
    for tic in CFG["hosts"]:
        control = ir.CONTROLS[str(tic)]
        products = sorted(control["products"].items())
        if [p[1] for p in products] != CFG["products"][str(tic)]:
            raise ValueError("Control products changed")
        series[tic] = []
        for name, pin in products:
            path = objects / pin
            if path.is_symlink() or ir.digest(path) != pin:
                raise ValueError("Invalid control bytes")
            meta = science.validate(path, tic, int(name.split("-s")[1][:4]))
            raw = science.raw(path)
            keep = mask(raw[0], control["reference"])
            meta.update(
                product=name,
                sha256=pin,
                logg_cgs=fits.getval(path, "LOGG", ext=0),
                known=control["reference"],
                quality_selected=len(keep),
                post_mask=int(keep.sum()),
            )
            inputs.append(meta)
            series[tic].append((meta, raw, keep))
    return inputs, series


def mask(t, known):
    half = known["period_d"] / 2
    dt = t - (known["epoch_bjd_tdb"] - 2457000)
    return np.abs((dt + half / 2) % half - half / 2) > 0.75 * known["duration_h"] / 24


def recipe(inputs):
    code = [
        Path(p).resolve()
        for p in (__file__, ir.__file__, mc.__file__, science.__file__)
    ]
    return dict(
        label=LABEL,
        config=CFG,
        inputs=inputs,
        prep=science.PREP,
        sources={
            p.name: ir.digest(p)
            for p in code
            + [PLAN, ROOT / "uv.lock", ROOT / "src/exoseeker/controls.json"]
        },
        python=platform.python_version(),
        system=platform.platform(),
        packages={
            n: version(n)
            for n in (
                "numpy",
                "scipy",
                "batman-package",
                "setuptools",
                "astropy",
                "psutil",
            )
        },
    )


def plan():
    for kind in ["original", "inverted"]:
        for tic in CFG["hosts"]:
            yield dict(kind=kind, tic=tic)
    for i in range(CFG["sign_repeats"]):
        for tic in CFG["hosts"]:
            yield dict(kind="sign", tic=tic, draw=i, seed=[CFG["seed"], tic, 0, i])
    for i in range(CFG["repeats"]):
        for j, period in enumerate(CFG["period_bins_d"]):
            for k, ratio in enumerate(CFG["radius_ratios"]):
                for tic in CFG["hosts"]:
                    yield dict(
                        kind="injection",
                        tic=tic,
                        draw=i,
                        period=period,
                        radius_ratio=ratio,
                        seed=[CFG["seed"], tic, 1, j, k, i],
                    )


def draw(case, meta):
    rng = np.random.Generator(np.random.PCG64(case["seed"]))
    p = math.exp(rng.uniform(*np.log(case["period"])))
    impact = rng.uniform(0, 0.8)
    g = 10 ** meta["logg_cgs"] / 100
    a = (g * (p * 86400) ** 2 / (4 * math.pi**2 * meta["RADIUS"] * R_sun.value)) ** (
        1 / 3
    )
    radius = case["radius_ratio"]
    inc = math.acos(impact / a)
    duration = (
        p
        / math.pi
        * math.asin(math.sqrt((1 + radius) ** 2 - impact**2) / (a * math.sin(inc)))
    )
    return dict(
        period_d=p,
        epoch_btjd=meta["TSTART"] + rng.uniform(0, p),
        radius_ratio=radius,
        impact=impact,
        a_over_r=a,
        inclination_deg=math.degrees(inc),
        duration_d=duration,
    )


def process(sectors, truth=None):
    curves = {arm: [] for arm in ARMS}
    rel, support = [], []
    for meta, raw, keep in sectors:
        t, flux, err, cadence = raw
        if truth is None:
            full = science.detrend(*raw)
            factor = np.ones_like(t)
        else:
            full, factor = ir.inject(raw, truth)
        curves["masked"].append(
            science.detrend(
                t[keep], (flux * factor)[keep], (err * factor)[keep], cadence
            )
        )
        subtracted, donors = mc.subtract(full, cadence, meta["known"]["period_d"])
        curves["subtracted"].append(subtracted)
        rel.append(factor)
        support.append([int(donors.min()), int(donors.max())])
    return (
        {arm: science.combine(v) for arm, v in curves.items()},
        np.concatenate(rel),
        support,
    )


def transformed(case, sectors, clean):
    if case["kind"] == "original":
        return clean
    if case["kind"] == "inverted":
        return {arm: c | dict(y=2 - c["y"]) for arm, c in clean.items()}
    rng = np.random.Generator(np.random.PCG64(case["seed"]))
    signs = []
    for meta, raw, _ in sectors:
        bins = np.floor((raw[0] - meta["TSTART"]) / CFG["sign_block_d"]).astype(int)
        bins -= bins.min()
        signs.append(rng.choice([-1, 1], size=1 + bins.max())[bins])
    full = clean["subtracted"]["t"]
    s = np.concatenate(signs)
    return {
        arm: c | dict(y=1 + (c["y"] - 1) * s[np.searchsorted(full, c["t"])])
        for arm, c in clean.items()
    }


def strongest(c, cadence):
    peak = science.search(c["t"], c["y"], c["e"], CFG["grid"])
    p = {k: float(v) for k, v in peak.items() if np.ndim(v) == 0}
    box = dict(
        period_d=p["period_d"], epoch_btjd=p["transit_time"], duration_d=p["duration"]
    )
    n = ir.score(c["t"], box, p, cadence)["observable"]
    return p | dict(boxes=n, trigger=n >= 3 and p["depth_snr"] >= CFG["min_depth_snr"])


def evaluate(case, sectors, clean, baseline):
    meta = sectors[0][0]
    cadence = meta["TIMEDEL"]
    if case["kind"] != "injection":
        curves = transformed(case, sectors, clean)
        return {arm: strongest(c, cadence) for arm, c in curves.items()}
    truth = draw(case, meta)
    curves, rel, support = process(sectors, truth)
    t = curves["subtracted"]["t"]
    mask_t = curves["masked"]["t"]
    shared = np.searchsorted(t, mask_t)
    out = dict(
        truth=truth,
        depth_ppm=float(1e6 * (1 - rel.min())),
        donor_range=support,
        overlapping_centers=mc.known_overlap(t, truth, cadence, meta["known"]),
    )
    for arm, c in curves.items():
        peak = strongest(c, cadence)
        check = ir.score(c["t"], truth, peak, cadence)
        pre = ir.score(c["t"], truth, baseline[arm], cadence)["match"]
        residual = 1 - c["y"] / clean[arm]["y"]
        ix = shared[rel[shared] < 1]
        diff = residual[rel[shared] < 1] if arm == "masked" else residual[ix]
        retained = float(diff.mean() / (1 - rel[ix]).mean()) if len(ix) else None
        out[arm] = dict(
            **peak,
            **check,
            confounded=pre,
            recovered=check["match"] and not pre and peak["trigger"],
            shared_retention=retained,
        )
    return out


def bounds(value, n, paired=False):
    width = (2 if paired else 1) * math.sqrt(math.log(40) / (2 * n))
    return [max(-1 if paired else 0, value - width), min(1, value + width)]


def tally(rows, intervals=False):
    n = len(rows)
    out = dict(n=n)
    for arm in ARMS:
        out[arm] = sum(r[arm]["recovered"] for r in rows)
        if n and intervals:
            out[arm + "_bounds"] = bounds(out[arm] / n, n)
    if n and intervals:
        out["difference_bounds"] = bounds(
            (out["subtracted"] - out["masked"]) / n, n, True
        )
    return out


def summarize(records, key, checks, total, updated):
    injected = [r for r in records if r["case"]["kind"] == "injection"]
    controls = [r for r in records if r["case"]["kind"] != "injection"]
    complete = len(records) == total
    cells = []
    for p in CFG["period_bins_d"]:
        for k in CFG["radius_ratios"]:
            group = [
                r
                for r in injected
                if r["case"]["period"] == p and r["case"]["radius_ratio"] == k
            ]
            cells.append(dict(period=p, radius_ratio=k, **tally(group, complete)))

    def triggers(group):
        return {arm: sum(r[arm]["trigger"] for r in group) for arm in ARMS}

    out = dict(
        schema=CFG["schema"],
        label=LABEL,
        recipe=key,
        checkpoints=checks,
        results_sha256=digest(records),
        updated=updated,
        completed=len(records),
        total=total,
        injections=len(injected),
        controls=len(controls),
        cells=cells,
        limitations=LIMITS,
        triggers=triggers(controls),
        **tally(injected, complete),
        hosts={
            str(tic): tally([r for r in injected if r["case"]["tic"] == tic], complete)
            for tic in CFG["hosts"]
        },
        by_control={
            k: triggers([r for r in controls if r["case"]["kind"] == k])
            for k in ("original", "inverted", "sign")
        },
        available=tally([r for r in injected if r["subtracted"]["observable"] >= 3]),
        common=tally(
            [r for r in injected if min(r[a]["observable"] for a in ARMS) >= 3]
        ),
        overlap=tally([r for r in injected if r["overlapping_centers"] > 0]),
        aliases={
            a: sum(r[a]["period_alias"] is not None for r in injected) for a in ARMS
        },
        confounded={a: sum(r[a]["confounded"] for r in injected) for a in ARMS},
    )
    return out | dict(sha256=digest(out))


def write(path, data, replace=False):
    raw = pack(data)
    if not replace and path.exists():
        if path.is_symlink() or path.read_bytes() != raw:
            raise ValueError("Existing record mismatch")
        return
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "data"
        with staged.open("wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        if staged.read_bytes() != raw:
            raise OSError("Trial write failed")
        if replace:
            os.replace(staged, path)
        else:
            os.link(staged, path)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def cached(folder, key, cases):
    out = {}
    for path in folder.glob("*.json"):
        if path.name == "recipe.json":
            continue
        raw = path.read_bytes()
        if path.is_symlink() or hashlib.sha256(raw).hexdigest() != path.stem:
            raise ValueError("Damaged trial checkpoint")
        d = json.loads(raw)
        i = d["index"]
        if (
            d["recipe"] != key
            or not 0 <= i < len(cases)
            or d["data"]["case"] != cases[i]
            or i in out
            or d["label"] != LABEL
        ):
            raise ValueError("Checkpoint identity mismatch")
        out[i] = (path.stem, d["data"], d["completed"])
    return out


def guard(output, started):
    if time.monotonic() - started >= CFG["max_wall_s"]:
        raise RuntimeError("Time budget reached. Resume with the same command.")
    if psutil.virtual_memory().percent >= 95:
        raise RuntimeError("Host memory pressure. Resume when memory is available.")
    if shutil.disk_usage(output).free < CFG["reserve_disk_mb"] * 2**20:
        raise RuntimeError("Disk reserve reached")
    if (
        sum(p.stat().st_size for p in output.rglob("*") if p.is_file()) + 2**20
        > CFG["max_disk_mb"] * 2**20
    ):
        raise RuntimeError("Experiment storage limit")


def execute(objects, output, steps):
    started = time.monotonic()
    guard(output, started)
    inputs, series = load_inputs(objects)
    settings = recipe(inputs)
    key = digest(settings)
    folder = output / key
    folder.mkdir(exist_ok=True)
    if folder.is_symlink():
        raise ValueError("Unexpected result link")
    write(folder / "recipe.json", settings)
    cases = list(plan())
    cache = cached(folder, key, cases)
    records, checks, clean, baseline = [], [], {}, {}
    count = 0
    updated = ""

    def progress():
        summary = summarize(records, key, checks, len(cases), updated)
        if len(records) == len(cases):
            write(folder / (digest(summary) + ".summary"), summary)
        write(output / "summary.json", summary, replace=True)

    for i, case in enumerate(cases):
        tic = case["tic"]
        if i not in cache:
            if count >= steps:
                break
            guard(output, started)
            tick = time.monotonic()
            if tic not in clean:
                clean[tic] = process(series[tic])[0]
            data = dict(
                case=case, **evaluate(case, series[tic], clean[tic], baseline.get(tic))
            )
            checkpoint = dict(
                label=LABEL,
                index=i,
                recipe=key,
                data=data,
                completed=utc(),
                elapsed_s=time.monotonic() - tick,
                rss=psutil.Process().memory_info().rss,
            )
            h = digest(checkpoint)
            path = folder / (h + ".json")
            write(path, checkpoint)
            if ir.digest(path) != h:
                raise OSError("Trial checkpoint checksum failed")
            observed = checkpoint["completed"]
            count += 1
            print(f"{i + 1}/{len(cases)} · TIC {tic} · {case['kind']}", flush=True)
        else:
            h, data, observed = cache[i]
        updated = max(updated, observed)
        if case["kind"] == "original":
            baseline[tic] = data
        records.append(data)
        checks.append(h)
        if i not in cache:
            progress()
    if not count or len(records) != len(cases) or len(cases) - 1 in cache:
        progress()
    return count


def run(objects, output, steps=100):
    output = output.resolve()
    if output.is_relative_to(ROOT / "data") or output.is_relative_to(
        objects.resolve().parent
    ):
        raise ValueError("Keep synthetic outputs outside the live store")
    output.mkdir(parents=True, exist_ok=True)
    existing = output / "summary.json"
    if existing.exists() and (
        existing.is_symlink()
        or json.loads(existing.read_bytes()).get("schema") != CFG["schema"]
    ):
        raise ValueError("Foreign output directory")
    with (output / "trials.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return execute(objects, output, steps)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--objects", type=Path, default=ROOT / "data/objects")
    cli.add_argument("--output", type=Path, default=ROOT / "results/paired")
    cli.add_argument(
        "--steps", type=int, choices=range(1, 101), metavar="1..100", default=100
    )
    args = cli.parse_args()
    print(LABEL, flush=True)
    print("New checkpoints", run(args.objects, args.output, args.steps))
