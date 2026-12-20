"""Blind primary-event measurements and prespecified host-level decisions."""

import math

import numpy as np

from exoseeker import science
from experiments.pilot.run import wilson
from experiments.prospective import methods

WARNING = "repeated centrally peaked primary"
MATCH = dict(
    endpoint_minutes={"planet": 20, "EB": 60},
    min_events=3,
    eb_aliases=[0.5, 1.0, 2.0],
    period_relative=0.002,
)


def _event(curve, mid, width):
    x = (curve["t"] - mid) / width
    masks = (
        abs(x) <= 0.15,
        (x >= -0.48) & (x <= -0.30),
        (x >= 0.30) & (x <= 0.48),
        (x >= -1.25) & (x <= -0.85),
        (x >= 0.85) & (x <= 1.25),
    )
    counts = [int(m.sum()) for m in masks]
    if min(counts) < 4:
        return None
    center, left, right, pre, post = [float(np.median(curve["y"][m])) for m in masks]
    # Approximate variance of the average wing median minus core median.
    # Shoulders enter only D, so their uncertainties do not enter A.
    var = (
        math.pi
        / 2
        * sum(
            weight * float(np.square(curve["e"][m]).sum()) / n**2
            for weight, m, n in zip((1, 0.25, 0.25), masks[:3], counts[:3], strict=True)
        )
    )
    depth = (pre + post) / 2 - center
    return dict(
        btjd=mid,
        points=counts,
        depth=depth,
        rise=(left + right) / 2 - center,
        formal_error=math.sqrt(var),
        bilateral=depth > 0 and min(left, right) > center,
        medians=[center, left, right, pre, post],
    )


def shape(curve, signal):
    width = signal["duration_h"] / 24
    if signal["depth_percent"] <= 0 or signal["period_d"] <= 3 * width:
        return dict(events=[], score=None, reason="overlap or nonpositive depth")
    events = []
    for window in signal["sampled_events"]:
        event = _event(curve, window["btjd"], width)
        if event is not None:
            events.append(event)
    n = len(events)
    if n < 4:
        return dict(events=events, score=None, reason="too few complete events")

    depth = float(np.median([r["depth"] for r in events]))
    rises = np.array([r["rise"] for r in events])
    rise = float(np.median(rises))
    scatter = float(1.4826 * np.median(abs(rises - rise)))
    floor = float(np.median([r["formal_error"] for r in events]))
    scale = max(scatter, floor) * math.sqrt(math.pi / (2 * n))
    fraction = sum(r["bilateral"] for r in events) / n
    coherent = fraction >= 0.8 and rise > 4 * scale
    return dict(
        events=events,
        median_depth=depth,
        median_rise=rise,
        scatter=scatter,
        floor=floor,
        scale=scale,
        bilateral_fraction=fraction,
        coherent=coherent,
        score=rise / depth if coherent else 0.0,
    )


def measure(path):
    """Retain exactly the worker peak and flags. No ephemeris or class input."""
    curve = science.detrend(*science.raw(path))
    signal = science.vet(curve, science.search(curve["t"], curve["y"], curve["e"]))
    return dict(signal=signal, shape=shape(curve, signal))


def describe(ref, record):
    signal, diagnostic = record["signal"], record["shape"]
    return (
        {key: ref[key] for key in ("tic", "name", "sector", "kind", "product")}
        | dict(
            reference_period_d=ref["period_d"],
            reference_epoch_bjd_tdb=ref["epoch_bjd_tdb"],
            period_d=signal["period_d"],
            duration_h=signal["duration_h"],
            depth_percent=signal["depth_percent"],
            events=len(signal["sampled_events"]),
            before=signal["flags"],
            score=diagnostic["score"],
            supported=len(diagnostic["events"]),
            reason=diagnostic.get("reason"),
        )
        | methods.match(ref, signal, MATCH)
    )


def eligible(rows):
    return [
        r
        for r in rows
        if r["kind"] == "planet"
        and r["matched"]
        and not r["before"]
        and r["score"] is not None
    ]


def boundary(calibration_rows):
    controls = eligible(calibration_rows)
    return dict(
        contributing_tics=[r["tic"] for r in controls],
        cutoff=max([0.35, *(r["score"] for r in controls)]),
    )


def compare(rows, frozen, *, evaluation):
    if any(r["kind"] not in {"planet", "EB"} for r in rows):
        raise ValueError("Unexpected control class")
    if len({r["tic"] for r in rows}) != len(rows):
        raise ValueError("Duplicate host")
    after = [
        r
        | dict(
            after=r["before"]
            + (
                [WARNING]
                if r["score"] is not None and r["score"] > frozen["cutoff"]
                else []
            )
        )
        for r in rows
    ]
    metrics = methods.summarize(after)
    total = metrics["planet"]["matched"]["total"]
    n = len(eligible(after))
    metrics["planet"]["eligible"] = dict(n=n, total=total, wilson95=wilson(n, total))
    report = dict(cases=after, metrics=metrics, **frozen)
    if evaluation:
        checks = dict(
            calibration_support=len(frozen["contributing_tics"]) >= 2,
            evaluation_support=total > 0 and 2 * n >= total,
            binary_gain=metrics["EB"]["new_warnings"]["n"] > 0,
            no_planet_harm=metrics["planet"]["new_warnings"]["n"] == 0,
        )
        report.update(checks=checks, criterion_met=all(checks.values()))
    return report
