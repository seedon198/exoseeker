"""Exploratory TESS event sampling and moment-centroid displacement."""

import numpy as np
from astropy.io import fits

CONFIG = dict(
    min_points=3,
    central_half_width=0.25,
    shoulder_start=0.65,
    shoulder_end=1.15,
    columns=["MOM_CENTR1", "MOM_CENTR2"],
    quality=0,
)


def event_offsets(t, xy, mid, duration, cfg):
    phase = (t - mid) / duration
    centre = abs(phase) <= cfg["central_half_width"]
    left = (phase >= -cfg["shoulder_end"]) & (phase <= -cfg["shoulder_start"])
    right = (phase >= cfg["shoulder_start"]) & (phase <= cfg["shoulder_end"])
    groups = [centre, left, right]
    counts = [int(mask.sum()) for mask in groups]
    record = dict(
        btjd=mid,
        central=counts[0],
        left=counts[1],
        right=counts[2],
        in_box=int((abs(phase) < 0.5).sum()),
        supported=min(counts) >= cfg["min_points"],
        offset=None,
    )
    if record["supported"] and xy is not None:
        masks = [g & np.isfinite(xy).all(axis=1) for g in groups]
        if min(int(mask.sum()) for mask in masks) >= cfg["min_points"]:
            tc, tl, tr = [np.median(t[m]) for m in masks]
            c, before, after = [np.median(xy[m], axis=0) for m in masks]
            # Linear interpolation between flanking medians removes a local linear drift.
            record["offset"] = (
                (c - (before + (after - before) * (tc - tl) / (tr - tl))) * 1000
            ).tolist()
    return record


def sector_events(path, signal, cfg):
    with fits.open(path, memmap=False) as hdus:
        h = hdus["LIGHTCURVE"]
        f = h.data
        sector = hdus[0].header["SECTOR"]
        good = (
            (f["QUALITY"] == cfg["quality"])
            & np.isfinite(f["TIME"])
            & np.isfinite(f["PDCSAP_FLUX"])
            & np.isfinite(f["PDCSAP_FLUX_ERR"])
            & (f["PDCSAP_FLUX_ERR"] > 0)
        )
        t = np.asarray(f["TIME"][good], float)
        xy = None
        if all(
            k in h.columns.names and h.columns[k].unit == "pixel"
            for k in cfg["columns"]
        ):
            xy = np.column_stack([f[k][good] for k in cfg["columns"]]).astype(float)
    duration = signal["duration_h"] / 24
    events = []
    for event in signal["sampled_events"]:
        mid = event["btjd"]
        if t[0] - duration / 2 <= mid <= t[-1] + duration / 2:
            events.append(
                event_offsets(t, xy, mid, duration, cfg) | dict(sector=sector)
            )
    offsets = [e["offset"] for e in events if e["offset"] is not None]
    dx = dy = mad_x = mad_y = None
    if offsets:
        med = np.median(offsets, axis=0)
        dx, dy = med.tolist()
        mad_x, mad_y = np.median(abs(np.array(offsets) - med), axis=0).tolist()
    return events, dict(
        sector=sector,
        n_events=len(offsets),
        dx_millipixel=dx,
        dy_millipixel=dy,
        mad_x_millipixel=mad_x,
        mad_y_millipixel=mad_y,
    )


def diagnose(paths, signal, cfg):
    events = []
    centroids = []
    for path in paths:
        sector, summary = sector_events(path, signal, cfg)
        events.extend(sector)
        centroids.append(summary)
    return dict(
        windows=len(events),
        supported=sum(e["supported"] for e in events),
        central_points=sum(e["central"] for e in events),
        in_box_points=sum(e["in_box"] for e in events),
        centroids=centroids,
        events=events,
        config=cfg,
        limitations="Exploratory relative centroid motion. No difference imaging, physical localization or calibrated significance.",
    )
