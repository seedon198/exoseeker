"""Development-control analyses only. Times in BTJD and durations in days internally."""

import numpy as np
from astropy.io import fits
from astropy.timeseries import BoxLeastSquares
from scipy.ndimage import median_filter

PREP = {"window_d": 0.75, "gap_d": 0.2, "quality": 0, "flux": "PDCSAP_FLUX"}
GRID = {
    "low_d": 0.5,
    "high_d": 8.0,
    "hours": [1, 1.5, 2, 2.5, 3, 4, 5],
    "frequency_factor": 2,
    "oversample": 10,
}
CHECK = {
    "period_relative": 0.002,
    "epoch_minutes": 20,
    "duration_relative": 0.35,
    "depth_relative": 0.35,
}


def validate(path, tic, sector):
    with fits.open(path, memmap=False) as hdus:
        hdus.verify("exception")
        for h in hdus:
            # These SPOC files carry CHECKSUM without DATASUM. Astropy 8
            # assumes zero data sum in that case. Verify the whole padded HDU.
            info = h.fileinfo()
            count = (info["datLoc"] + info["datSpan"] - info["hdrLoc"]) // 4
            words = np.fromfile(path, dtype=">u4", count=count, offset=info["hdrLoc"])
            total = int(words.sum(dtype=np.uint64))
            if (
                "CHECKSUM" not in h.header
                or words.size != count
                or not total
                or total % 0xFFFFFFFF
                or h.verify_datasum() == 0
            ):
                raise ValueError("Missing or invalid FITS checksum")
        p = hdus[0].header
        h = hdus["LIGHTCURVE"]
        if p["TELESCOP"] != "TESS" or p["TICID"] != tic or p["SECTOR"] != sector:
            raise ValueError("Unexpected observation")
        for key, expected in {
            "TICID": tic,
            "TIMESYS": "TDB",
            "TIMEREF": "SOLARSYSTEM",
            "BJDREFI": 2457000,
            "BJDREFF": 0,
            "TIMEUNIT": "d",
        }.items():
            if h.header[key] != expected:
                raise ValueError(f"Unsupported {key}")
        if not 0 < h.header["TIMEDEL"] < 0.01 or not 100 < len(h.data) < 100000:
            raise ValueError("Unsupported cadence or length")
        for field in ["SAP_FLUX", "PDCSAP_FLUX", "SAP_FLUX_ERR", "PDCSAP_FLUX_ERR"]:
            if h.columns[field].unit != "e-/s":
                raise ValueError("Unexpected flux units")
        return {
            **{
                k: p.get(k)
                for k in "TICID SECTOR PROCVER DATA_REL CAMERA CCD RA_OBJ DEC_OBJ RADIUS TEFF TESSMAG TSTART TSTOP".split()
            },
            **{k: h.header[k] for k in "TIMEDEL CROWDSAP FLFRCSAP".split()},
            "rows": len(h.data),
        }


def raw(path, config=PREP):
    with fits.open(path, memmap=False) as hdus:
        h = hdus["LIGHTCURVE"]
        t, y, e = (
            np.array(h.data[k], float)
            for k in ("TIME", config["flux"], config["flux"] + "_ERR")
        )
        good = (
            (h.data["QUALITY"] == config["quality"])
            & np.isfinite(t)
            & np.isfinite(y)
            & np.isfinite(e)
            & (e > 0)
        )
        if good.sum() < 100 or (np.diff(t[good]) <= 0).any():
            raise ValueError("Insufficient or unordered good cadences")
        return t[good], y[good], e[good], h.header["TIMEDEL"]


def detrend(t, y, e, cadence, config=PREP):
    # Use time gaps as boundaries. Never interpolate flux into missing cadences.
    width = max(3, round(config["window_d"] / cadence) | 1)
    baseline = np.empty_like(y)
    for ix in np.split(
        np.arange(t.size), np.flatnonzero(np.diff(t) > config["gap_d"]) + 1
    ):
        baseline[ix] = median_filter(
            y[ix], size=min(width, len(ix) // 2 * 2 + 1), mode="reflect"
        )
    if (baseline <= 0).any():
        raise ValueError("Nonpositive trend")
    return dict(t=t, y=y / baseline, e=e / baseline, flux=y, trend=baseline)


def combine(curves):
    result = {k: np.concatenate([c[k] for c in curves]) for k in curves[0]}
    order = np.argsort(result["t"])
    if (np.diff(result["t"][order]) <= 0).any():
        raise ValueError("Overlapping duplicate times")
    return {k: v[order] for k, v in result.items()}


def search(t, y, e, config=GRID):
    bls = BoxLeastSquares(t, y, dy=e)
    durations = np.array(config["hours"]) / 24
    power = bls.autopower(
        durations,
        minimum_period=config["low_d"],
        maximum_period=config["high_d"],
        frequency_factor=config["frequency_factor"],
        oversample=config["oversample"],
        objective="likelihood",
    )
    if not np.isfinite(power.power).all():
        raise ValueError("Nonfinite periodogram")
    i = np.argmax(power.power)
    # Refine within two adjacent coarse bins. Remain inside the specified band.
    fine = bls.power(
        np.linspace(
            max(config["low_d"], power.period[max(0, i - 2)]),
            min(config["high_d"], power.period[min(i + 2, len(power.period) - 1)]),
            81,
        ),
        np.arange(10, 51) / 240,
        oversample=30,
        objective="likelihood",
    )
    j = np.argmax(fine.power)
    return dict(
        period=power.period,
        power=power.power,
        **{
            k: fine[k][j]
            for k in ("duration", "depth", "depth_err", "depth_snr", "transit_time")
        },
        period_d=fine.period[j],
    )


def vet(curve, peak):
    t, y, e = (curve[k] for k in ("t", "y", "e"))
    p, d, t0, depth, err, snr = (
        float(peak[k])
        for k in (
            "period_d",
            "duration",
            "transit_time",
            "depth",
            "depth_err",
            "depth_snr",
        )
    )
    stats = BoxLeastSquares(t, y, dy=e).compute_stats(p, d, t0)
    odd, even, secondary = (
        stats[k] for k in ("depth_odd", "depth_even", "depth_phased")
    )
    diff = abs(odd[0] - even[0])
    flags = []
    if diff > max(5 * np.hypot(odd[1], even[1]), 0.05 * depth):
        flags.append("odd/even mismatch")
    if secondary[0] > max(5 * secondary[1], 0.2 * depth):
        flags.append("strong half-phase dip")
    if depth > 0.05:
        flags.append("deep eclipse")
    events = [
        {"btjd": float(a), "points": int(n)}
        for a, n in zip(stats["transit_times"], stats["per_transit_count"])
        if n >= 3
    ]
    if len(events) < 3:
        flags.append("few sampled events")
    return dict(
        period_d=p,
        epoch_bjd_tdb=t0 + 2457000,
        duration_h=d * 24,
        depth_percent=depth * 100,
        white_noise_snr=snr,
        formal_depth_error_percent=err * 100,
        baseline_d=float(np.ptp(t)),
        odd_even_secondary_percent=[
            float(x[0]) * 100 if np.isfinite(x[0]) else None
            for x in (odd, even, secondary)
        ],
        sampled_events=events,
        flags=flags,
        points=len(t),
    )


def compare(signal, ref, limits=CHECK):
    p = ref["period_d"]
    ratio = min((0.5, 1, 2), key=lambda r: abs(signal["period_d"] / p - r))
    delta = signal["epoch_bjd_tdb"] - ref["epoch_bjd_tdb"]
    dt = (delta + p / 2) % p - p / 2
    residuals = dict(
        period_relative=signal["period_d"] / p - 1, epoch_minutes=dt * 1440
    )
    if ref["kind"] == "planet":
        for key, field in [
            ("duration_relative", "duration_h"),
            ("depth_relative", "depth_percent"),
        ]:
            residuals[key] = signal[field] / ref[field] - 1
        passed = (
            all(abs(v) <= limits[k] for k, v in residuals.items())
            and len(signal["sampled_events"]) >= 3
        )
        label = "known planet control recovered" if passed else "planet control missed"
    else:
        # Half-period and displaced secondary are plausible for these specific EBs.
        matched = (
            abs(signal["period_d"] / (p * ratio) - 1) <= limits["period_relative"]
            and min(abs(dt), p / 2 - abs(dt)) <= signal["duration_h"] / 24
        )
        label = "exclude catalogued EB control" if matched else "EB match unresolved"
    return dict(
        signal=signal,
        reference=ref,
        residuals=residuals,
        nearest_period_ratio=ratio,
        outcome=label,
        novelty="not assessed",
        sample="development control",
    )
