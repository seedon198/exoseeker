"""Development-only test of two fixed detrenders on five real SPOC controls."""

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
MANIFEST = ROOT / "src/exoseeker/controls.json"
CASES = (
    (100100827, (2,)),
    (402026209, (2,)),
    (9054370, (2,)),
    (8989778, (2,)),
    (100100827, (2, 3)),
)
METHODS = ("sample_median", "time_quadratic")
PREP = science.PREP | dict(window_d=1.25)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def local_quadratic(t, flux, err):
    """Unweighted local regression at observed times, split at large gaps."""
    half = PREP["window_d"] / 2
    trend = np.empty_like(flux)
    cuts = np.flatnonzero(np.diff(t) > PREP["gap_d"]) + 1
    for indices in np.split(np.arange(t.size), cuts):
        times = t[indices]
        left = times.searchsorted(times - half)
        right = times.searchsorted(times + half, side="right")
        for i, a, b in zip(indices, left, right, strict=True):
            window = indices[a:b]
            offset = (t[window] - t[i]) / half
            design = np.column_stack((np.ones_like(offset), offset, offset**2))
            coef, _, rank, _ = np.linalg.lstsq(design, flux[window], rcond=None)
            if rank < 3 or not np.isfinite(coef[0]) or coef[0] <= 0:
                raise ValueError("Unsupported local polynomial fit")
            trend[i] = coef[0]
    return dict(t=t, y=flux / trend, e=err / trend, flux=flux, trend=trend)


def encode(obj):
    return json.dumps(
        obj, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode()


def execute(objects, folder):
    folder.mkdir(parents=True, exist_ok=True)
    controls = json.loads(MANIFEST.read_bytes())
    settings = dict(
        script_sha256=digest(Path(__file__)),
        science_sha256=digest(Path(science.__file__)),
        lock_sha256=digest(ROOT / "uv.lock"),
        manifest_sha256=digest(MANIFEST),
        python=platform.python_version(),
        platform=platform.platform(),
        versions={name: version(name) for name in ("numpy", "scipy", "astropy")},
        preprocessing=PREP,
        search=science.GRID,
        criteria=science.CHECK,
    )
    raw = {}
    curves = {}
    for tic, sectors in CASES:
        control = controls[str(tic)]
        inputs = []
        for sector in sectors:
            name, key = next(
                (n, h)
                for n, h in control["products"].items()
                if f"-s{sector:04d}-" in n
            )
            if key not in raw:
                path = objects / key
                if digest(path) != key:
                    raise ValueError("Input checksum mismatch")
                science.validate(path, tic, sector)
                raw[key] = science.raw(path)
            inputs.append(dict(name=name, sector=sector, sha256=key))
        for method in METHODS:
            recipe = dict(tic=tic, inputs=inputs, method=method, settings=settings)
            fingerprint = hashlib.sha256(encode(recipe)).hexdigest()
            matches = list(folder.glob(f"{fingerprint}-*.json"))
            if matches:
                if (
                    len(matches) != 1
                    or digest(matches[0]) != matches[0].stem.split("-")[-1]
                ):
                    raise ValueError("Damaged or ambiguous report")
                print(tic, sectors, method, "cached", flush=True)
                continue
            start = time.perf_counter()
            parts = []
            for item in inputs:
                key = item["sha256"]
                if (method, key) not in curves:
                    curve = (
                        science.detrend(*raw[key], config=PREP)
                        if method == "sample_median"
                        else local_quadratic(*raw[key][:3])
                    )
                    curves[method, key] = curve
                parts.append(curves[method, key])
            curve = science.combine(parts)
            peak = science.search(curve["t"], curve["y"], curve["e"])
            signal = science.vet(curve, peak)
            comparison = science.compare(signal, control["reference"])
            report = dict(
                recipe=recipe,
                comparison=comparison,
                elapsed_s=time.perf_counter() - start,
                completed_utc=datetime.now(UTC).isoformat(),
                sample="development control",
            )
            blob = encode(report)
            key = hashlib.sha256(blob).hexdigest()
            target = folder / f"{fingerprint}-{key}.json"
            with NamedTemporaryFile(dir=folder) as f:
                f.write(blob)
                f.flush()
                os.fsync(f.fileno())
                if digest(Path(f.name)) != key:
                    raise OSError("Report failed verification")
                os.link(f.name, target)
                fd = os.open(folder, os.O_RDONLY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            print(
                tic,
                sectors,
                method,
                signal["period_d"],
                signal["duration_h"],
                signal["depth_percent"],
                signal["flags"],
                comparison["outcome"],
                flush=True,
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--objects", type=Path, default=ROOT / "data/objects")
    execute(parser.parse_args().objects, ROOT / "results/detrending")
