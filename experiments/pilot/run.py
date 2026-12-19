"""One blind BLS pass per new host. Expose references only to the scoring pass."""

import argparse
import json
import math
import os
import platform
import statistics
import time
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from exoseeker import science
from exoseeker.store import encode, identity, sha

from .fetch import (
    FROZEN,
    OUTPUT,
    PIN_DIGEST,
    ROOT,
    check,
    location,
    product_pins,
    protocol,
    publish,
)


def utc():
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def measure(path):
    """Reference-free detection and triage. Use only cadence, photometry, errors, flags and time."""
    t, flux, errors, cadence = science.raw(path)
    curve = science.detrend(t, flux, errors, cadence)
    return science.vet(curve, science.search(t, curve["y"], curve["e"]))


def recipe():
    return dict(
        schema="exoseeker.pilot.v1",
        sample="held-out pilot",
        protocol_sha256=FROZEN,
        pins_sha256=PIN_DIGEST,
        science_sha256=sha(Path(science.__file__)),
        runner_sha256=sha(Path(__file__)),
        fetch_sha256=sha(Path(__file__).with_name("fetch.py")),
        lock_sha256=sha(ROOT / "uv.lock"),
        python=platform.python_version(),
        platform=platform.platform(),
        dependencies={key: version(key) for key in ("numpy", "scipy", "astropy")},
    )


def blind_record(inputs, pin, run, raw, out):
    """Only product identities and checksums cross the boundary into the measurement pass."""
    tic, sector, name = inputs
    path = raw / name
    descriptor = dict(product=name, tic=tic, sector=sector)
    check(path, descriptor, pin)
    expected = descriptor | dict(
        product_sha256=pin, source_url=location(descriptor), recipe=run
    )
    target = out / f"result-{tic}.json"
    if not target.exists():
        before = time.monotonic()
        signal = measure(path)
        elapsed = time.monotonic() - before
        if sha(path) != pin:
            raise ValueError("FITS changed during measurement")
        payload = expected | dict(signal=signal, elapsed_s=elapsed, completed_utc=utc())
        publish(target, encode(payload | dict(sha256=identity(payload))).encode())
    return verify_record(target, expected)


def verify_record(target, expected):
    if target.is_symlink() or target.stat().st_size > 512000:
        raise ValueError("Unexpected measurement path or size")
    data = json.loads(target.read_bytes())
    if data.pop("sha256", None) != identity(data) or any(
        data.get(k) != v for k, v in expected.items()
    ):
        raise ValueError("Measurement integrity or recipe mismatch")
    return data


def score(ref, signal, cfg):
    eb = ref["kind"] == "EB"
    observed = signal["period_d"]
    p = ref["period_d"]
    ratios = cfg["eb_period_ratios"] if eb else [1.0]
    ratio = min(ratios, key=lambda r: abs(observed / (p * r) - 1))
    rel = observed / (p * ratio) - 1
    events = signal["sampled_events"]
    times = [events[0]["btjd"], events[-1]["btjd"]] if events else []
    offsets = [
        math.remainder(t - (ref["epoch_bjd_tdb"] - 2457000), p / 2 if eb else p) * 1440
        for t in times
    ]
    limit = (
        signal["duration_h"] * 60 * cfg["eb_epoch_widths"]
        if eb
        else cfg["planet_epoch_minutes"]
    )
    matched = (
        len(events) >= cfg["minimum_events"]
        and abs(rel) <= cfg["period_relative"]
        and all(abs(dt) <= limit for dt in offsets)
    )
    if not matched:
        outcome = "EB unresolved" if eb else "planet missed"
    elif eb:
        outcome = "EB flagged" if signal["flags"] else "EB unflagged"
    else:
        outcome = "planet flagged" if signal["flags"] else "planet unflagged"
    return dict(
        tic=ref["tic"],
        name=ref["name"],
        kind=ref["kind"],
        sector=ref["sector"],
        reference_period_d=p,
        reference_epoch_bjd_tdb=ref["epoch_bjd_tdb"],
        period_d=observed,
        epoch_bjd_tdb=signal["epoch_bjd_tdb"],
        duration_h=signal["duration_h"],
        depth_percent=signal["depth_percent"],
        event_count=len(events),
        flags=signal["flags"],
        matched=matched,
        outcome=outcome,
        nearest_allowed_ratio=ratio,
        period_relative_error=rel,
        endpoint_residuals_min=offsets,
        endpoint_tolerance_min=limit,
    )


def wilson(n, total):
    if not 0 <= n <= total:
        raise ValueError("Invalid binomial counts")
    if not total:
        return None
    z = statistics.NormalDist().inv_cdf(0.975)
    rate = n / total
    center = (n + z * z / 2) / (total + z * z)
    width = z * math.sqrt(n * (1 - rate) + z * z / 4) / (total + z * z)
    return [
        max(0.0, center - width) if n else 0.0,
        min(1.0, center + width) if n < total else 1.0,
    ]


def summarize(rows):
    planets = [r for r in rows if r["kind"] == "planet"]
    binaries = [r for r in rows if r["kind"] == "EB"]

    def count(group, flag=None):
        n = sum(
            1
            for r in group
            if r["matched"] and (flag is None or bool(r["flags"]) == flag)
        )
        return dict(n=n, total=len(group), wilson95=wilson(n, len(group)))

    return dict(
        planet_recovered=count(planets),
        planet_unflagged=count(planets, False),
        eb_matched=count(binaries),
        eb_flagged=count(binaries, True),
        eb_unflagged=count([r for r in binaries if r["matched"]], False),
    )


def run(raw=OUTPUT, out=OUTPUT):
    cfg = protocol()
    pins = product_pins()
    frozen = recipe()
    out.mkdir(parents=True, exist_ok=True)
    inputs = [(c["tic"], c["sector"], c["product"]) for c in cfg["cases"]]
    records = {}
    for tic, sector, name in inputs:
        records[tic] = blind_record((tic, sector, name), pins[name], frozen, raw, out)
    # No scoring or label-based selection until the entire blind pass is durable.
    cases = []
    for ref in cfg["cases"]:
        tic = ref["tic"]
        blind = records[tic]
        cases.append(
            score(ref, blind["signal"], cfg)
            | dict(
                measurement_sha256=sha(out / f"result-{tic}.json"),
                product_sha256=blind["product_sha256"],
                product=blind["product"],
                elapsed_s=blind["elapsed_s"],
            )
        )
    if frozen != recipe():
        raise ValueError("Recipe changed during analysis")
    report = frozen | dict(
        cases=cases,
        metrics=summarize(cases),
        completed_utc=max(r["completed_utc"] for r in records.values()),
        limitations="Purposive pilot. Catalog ephemeris agreement and flags only. No survey rates or independent verification.",
    )
    target = out / "report.json"
    publish(target, encode(report).encode())
    publish(out / "report.sha256", (sha(target) + "\n").encode())
    return report


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, default=OUTPUT)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    print(json.dumps(run(args.inputs, args.output)["metrics"], indent=2))
