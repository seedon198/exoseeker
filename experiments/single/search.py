"""Single-event detector. Takes observation arrays and the public search protocol only."""

import math
import os
import platform
import resource
from importlib.metadata import version
from pathlib import Path

if __name__ == "__main__":
    for name in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "MKL_NUM_THREADS",
    ):
        os.environ[name] = "1"
    resource.setrlimit(
        resource.RLIMIT_CPU, (60, resource.getrlimit(resource.RLIMIT_CPU)[1])
    )

import numpy as np

from exoseeker import science
from exoseeker.store import identity, sha

from .files import CFG, OUTPUT, PRODUCT, PROTOCOL, ROOT, init, load, read, save

STEP = CFG["step_min"] / 1440


def contrast(t, y, e, centers, width_h):
    """Measure all left, in-box and right weighted means on the observed times."""
    near, far = CFG["flank"]
    edges = np.array([-far, -near, -0.5, -1 / 6, 1 / 6, 0.5, near, far])
    cuts = np.searchsorted(t, centers[None, :] + edges[:, None] * width_h / 24)
    begin, end = cuts[[0, 2, 6]], cuts[[1, 5, 7]]
    sizes = end - begin
    thirds = np.diff(cuts[2:6], axis=0)
    nominal = width_h * 3600 / CFG["cadence_s"]
    support = np.all(
        sizes
        >= CFG["support"] * nominal * np.array([far - near, 1, far - near])[:, None],
        axis=0,
    )
    support &= np.all(thirds >= CFG["third_support"] * nominal / 3, axis=0)

    def sums(x):
        prefix = np.r_[0, np.cumsum(x)]
        return prefix[end] - prefix[begin]

    w = 1 / e**2
    weights = sums(w)
    with np.errstate(divide="ignore", invalid="ignore"):
        left, mid, right = sums(w * (t - t[0])) / weights
        a, b, c = sums(w * y) / weights
        u = (mid - left) / (right - left)
        base = (1 - u) * a + u * c
        variance = ((1 - u) ** 2 / weights[0]) + u**2 / weights[2]
        score = (base - b) / np.sqrt(variance + 1 / weights[1])
        depth = (base - b) / base
    valid = (
        np.all(weights > 0, axis=0)
        & (base > 0)
        & np.isfinite(depth)
        & np.isfinite(score)
    )
    return dict(
        score=score, depth=depth, counts=sizes, supported=support & valid, valid=valid
    )


def select(candidates):
    """Retain the highest ranked box and discard lower-ranked overlapping boxes."""
    ranked = sorted(
        candidates, key=lambda x: (-x["score"], x["index"], x["duration_h"])
    )
    kept = []
    for event in ranked:
        if all(
            2 * abs(event["index"] - k["index"]) * CFG["step_min"]
            >= (event["duration_h"] + k["duration_h"]) * 60
            for k in kept
        ):
            kept.append(event)
    return kept


def sensitivity(curve, event):
    """Drop consecutive time blocks at fixed geometry. Do not optimize the fit again."""
    t, y, e = curve
    center = event["btjd"]
    width = event["duration_h"]
    block = CFG["block_h"]
    outer = CFG["flank"][1] * width
    offsets = (t - center) * 24
    values = []
    for start in np.arange(-outer, outer, block):
        use = (offsets < start) | (offsets >= min(start + block, outer))
        m = contrast(t[use], y[use], e[use], np.array([center]), width)
        if m["valid"][0]:
            values.append(float(m["depth"][0] * 100))
    return dict(
        block_h=block,
        valid=len(values),
        min_percent=min(values) if values else None,
        max_percent=max(values) if values else None,
    )


def recurrence(event, centers, measures):
    """Summarize an observing window, without assigning an orbital period."""
    i = event["index"]
    depth = event["depth_percent"] / 100
    lo, hi = CFG["repeat_depth_ratio"]
    first = max(
        CFG["repeat_min_d"] * 1440, 2 * CFG["flank"][1] * event["duration_h"] * 60
    )
    step = CFG["step_min"]
    good = measures["supported"]
    matching = (
        good
        & (measures["score"] >= CFG["minimum_score"])
        & (measures["depth"] >= lo * depth)
        & (measures["depth"] <= hi * depth)
    )
    counts = dict(untested=0, all_failed=0, mixed=0, all_matched=0)
    spans = []
    for p in range(math.ceil(first / step), CFG["repeat_max_d"] * 1440 // step + 1):
        # Predicted centers share the original ten-minute grid.
        repeat = [j for j in range(i % p, len(centers), p) if j != i and good[j]]
        hits = sum(bool(matching[j]) for j in repeat)
        label = (
            "untested"
            if not repeat
            else "all_failed"
            if not hits
            else "mixed"
            if hits < len(repeat)
            else "all_matched"
        )
        counts[label] += 1
        if spans and spans[-1]["kind"] == label:
            spans[-1]["last_min"] = p * step
        else:
            spans.append(dict(kind=label, first_min=p * step, last_min=p * step))
    return dict(step_min=step, counts=counts, spans=spans)


def scan(curve, primary):
    t, y, e = curve
    centers = t[0] + STEP * np.arange(1 + math.floor((t[-1] - t[0]) / STEP))
    candidates = []
    supported = 0
    for width in CFG["durations_h"]:
        m = contrast(t, y, e, centers, width)
        supported += int(np.count_nonzero(m["supported"]))
        accepted = m["supported"] & (m["score"] >= CFG["minimum_score"])
        for j in np.flatnonzero(accepted):
            candidates.append(
                dict(
                    index=int(j),
                    btjd=float(centers[j]),
                    duration_h=width,
                    counts=m["counts"][:, j].tolist(),
                    depth_percent=float(m["depth"][j] * 100),
                    score=float(m["score"][j]),
                )
            )
    peaks = select(candidates)
    result = dict(
        start_btjd=float(t[0]),
        end_btjd=float(t[-1]),
        points=len(t),
        boxes=len(centers) * len(CFG["durations_h"]),
        supported=supported,
        above_cut=len(candidates),
        peaks=peaks,
    )
    if primary and peaks:
        top = peaks[0]
        result["block_omission"] = sensitivity(curve, top)
        result["recurrence"] = recurrence(
            top, centers, contrast(t, y, e, centers, top["duration_h"])
        )
    return result


def recipe():
    return dict(
        protocol=PROTOCOL,
        product=PRODUCT,
        code={
            p.name: sha(p)
            for p in [
                Path(__file__),
                Path(__file__).with_name("files.py"),
                Path(science.__file__),
                ROOT / "uv.lock",
            ]
        },
        python=platform.python_version(),
        versions={p: version(p) for p in ("numpy", "scipy", "astropy")},
    )


def measure():
    init()
    path = OUTPUT / CFG["product"]
    read(path, PRODUCT, CFG["bytes"])
    config = recipe()
    if config["code"]["science.py"] != CFG["science_sha256"]:
        raise ValueError("Supplied reader differs from the protocol")
    out = OUTPUT / f"blind-{identity(config)}.json"
    if out.exists():
        if load(out)["recipe"] != config:
            raise ValueError("Conflicting previous blind result")
        return out
    meta = science.validate(path, CFG["tic"], CFG["sector"])
    if abs(meta["TIMEDEL"] * 86400 - CFG["cadence_s"]) > 1e-6:
        raise ValueError("Unexpected cadence")
    data = {}
    for key in ("primary", "sensitivity"):
        t, y, e, _ = science.raw(path, dict(flux=CFG[key], quality=CFG["quality"]))
        data[key] = scan((t, y, e), key == "primary")
    save(
        out,
        dict(
            schema=CFG["schema"],
            label=CFG["label"],
            recipe=config,
            metadata=meta,
            **data,
        ),
    )
    return out


if __name__ == "__main__":
    print(measure())
