"""Label-free measurement, then cohort-level calibration and paired evaluation."""

import math

import numpy as np

from exoseeker import science
from experiments.pilot.run import wilson

WARNING = "repeated local half-phase decrement"


def local_secondary(curve, signal, settings):
    """Measure one box and its local shoulders per supported opposite phase."""
    t, y, e = (curve[key] for key in ("t", "y", "e"))
    period = signal["period_d"]
    width = signal["duration_h"] / 24
    depth = signal["depth_percent"] / 100
    t0 = signal["epoch_bjd_tdb"] - 2457000 + period / 2
    events = []
    if width * 4 >= period or depth <= 0:
        return dict(events=[], reason="overlap or nonpositive depth", score=None)
    for cycle in range(
        math.ceil((t[0] - t0) / period), math.floor((t[-1] - t0) / period) + 1
    ):
        mid = t0 + cycle * period
        x = (t - mid) / width
        masks = [abs(x) <= 0.5, (x >= -1.5) & (x <= -0.75), (x >= 0.75) & (x <= 1.5)]
        n = [int(m.sum()) for m in masks]
        if min(n) < settings["min_per_region"]:
            continue
        center, left, right = [float(np.median(y[m])) for m in masks]
        # Median standard error under iid Gaussian sampling, propagated
        # for two half-weighted shoulders minus one central median.
        variance = (
            math.pi
            / 2
            * sum(
                w * float(np.square(e[m]).sum()) / k**2
                for w, m, k in zip((1, 0.25, 0.25), masks, n, strict=True)
            )
        )
        events.append(
            dict(
                btjd=mid,
                points=n,
                decrement=(left + right) / 2 - center,
                formal_error=math.sqrt(variance),
            )
        )
    total = len(events)
    if total < settings["min_supported"]:
        return dict(events=events, reason="too few supported windows", score=None)
    dips = np.array([r["decrement"] for r in events])
    median = float(np.median(dips))
    scatter = float(1.4826 * np.median(np.abs(dips - median)))
    floor = float(np.median([r["formal_error"] for r in events]))
    scale = max(scatter, floor) * math.sqrt(math.pi / (2 * total))
    positive = float(np.mean(dips > 0))
    coherent = (
        positive >= settings["positive_fraction"]
        and median >= settings["minimum_contrast"] * scale
    )
    return dict(
        events=events,
        median=median,
        scatter=scatter,
        floor=floor,
        scale=scale,
        positive_fraction=positive,
        ratio=median / depth,
        coherent=coherent,
        score=median / depth if coherent else 0.0,
    )


def measure(path, settings):
    t, y, e, step = science.raw(path)
    curve = science.detrend(t, y, e, step)
    signal = science.vet(curve, science.search(t, curve["y"], curve["e"]))
    return dict(signal=signal, secondary=local_secondary(curve, signal, settings))


def match(ref, signal, cfg):
    binary = ref["kind"] == "EB"
    period = ref["period_d"]
    aliases = cfg["eb_aliases"] if binary else [1.0]
    alias = min(aliases, key=lambda a: abs(signal["period_d"] / (a * period) - 1))
    error = signal["period_d"] / (period * alias) - 1
    events = signal["sampled_events"]
    times = [events[0]["btjd"], events[-1]["btjd"]] if events else []
    residuals = [
        math.remainder(
            t - (ref["epoch_bjd_tdb"] - 2457000), period / 2 if binary else period
        )
        * 1440
        for t in times
    ]
    matched = (
        len(events) >= cfg["min_events"]
        and abs(error) <= cfg["period_relative"]
        and all(abs(v) <= cfg["endpoint_minutes"][ref["kind"]] for v in residuals)
    )
    return dict(
        matched=matched,
        ratio=alias,
        relative_error=error,
        endpoint_residuals_min=residuals,
    )


def describe(ref, measurement, cfg):
    signal = measurement["signal"]
    return (
        {key: ref[key] for key in ("tic", "name", "sector", "kind")}
        | dict(
            reference_period_d=ref["period_d"],
            period_d=signal["period_d"],
            duration_h=signal["duration_h"],
            depth_percent=signal["depth_percent"],
            events=len(signal["sampled_events"]),
            before=signal["flags"],
            score=measurement["secondary"]["score"],
            supported=len(measurement["secondary"]["events"]),
        )
        | match(ref, signal, cfg)
    )


def calibrate(rows, cfg):
    eligible = [
        r["score"]
        for r in rows
        if r["kind"] == "planet"
        and r["matched"]
        and not r["before"]
        and r["score"] is not None
    ]
    return max([cfg["diagnostic"]["ratio_floor"], *eligible])


def apply(row, cutoff):
    warn = row["score"] is not None and row["score"] > cutoff
    return row | dict(after=row["before"] + ([WARNING] if warn else []))


def summarize(rows):
    def count(subset, predicate):
        n = sum(int(bool(predicate(r))) for r in subset)
        return dict(n=n, total=len(subset), wilson95=wilson(n, len(subset)))

    result = {}
    for kind in ("planet", "EB"):
        subset = [r for r in rows if r["kind"] == kind]

        def success(row, arm):
            return row["matched"] and bool(row[arm]) == (kind == "EB")

        result[kind] = dict(
            matched=count(subset, lambda r: r["matched"]),
            before=count(subset, lambda r: success(r, "before")),
            after=count(subset, lambda r: success(r, "after")),
            new_warnings=count(
                subset, lambda r: r["matched"] and not r["before"] and r["after"]
            ),
            unresolved=count(subset, lambda r: not r["matched"]),
            unsupported=count(subset, lambda r: r["score"] is None),
        )
    return result
