"""Offline evidence inventory for local drafts of completed TESS controls."""

import math
from datetime import UTC, datetime

import erfa

from .catalogs import FIELDS
from .science import GRID, compare

BTJD_ZERO = 2457000
RECOVERY = "known planet control recovered"


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _bjd(as_of, ra_deg, dec_deg):
    """Geocentric BJD_TDB boundary, using only the locked ERFA tables."""
    t = datetime.fromtimestamp(as_of, UTC)
    utc = erfa.dtf2d(
        "UTC", t.year, t.month, t.day, t.hour, t.minute, t.second + t.microsecond * 1e-6
    )
    tt = erfa.taitt(*erfa.utctai(*utc))
    # No diurnal term at the geocentre. TT suffices for the TDB-TT series.
    tdb = erfa.tttdb(*tt, erfa.dtdb(*tt, 0, 0, 0, 0))
    _, earth = erfa.epv00(*tdb)
    direction = erfa.s2c(math.radians(ra_deg), math.radians(dec_deg))
    return float(sum(tdb) + earth["p"].dot(direction) * erfa.AULT / erfa.DAYSEC)


def _catalog(catalog, as_of):
    sources = set()
    direct = alias = False
    for check in catalog.get("checks") or []:
        source = check.get("source")
        if source not in FIELDS or check.get("error") or not check.get("snapshot"):
            continue
        sources.add(source)
        for match in check.get("matches") or []:
            if match.get("assessment") == "harmonic overlap":
                alias = True
            if (
                match.get("assessment") == "ephemeris overlap"
                and match.get("ratio") == 1
            ):
                if source == "PS" or match.get("disposition") in ("KP", "CP"):
                    direct = True
    checked = catalog.get("checked")
    dated = _finite(checked) and 0 < checked <= as_of
    stamp = (
        datetime.fromtimestamp(checked, UTC).strftime("%Y-%m-%d UTC")
        if dated
        else "date unavailable"
    )
    status = catalog.get("status")
    complete = dated and sources == FIELDS.keys()
    clear_period = (
        complete and direct and not alias and status == "Known planet ephemeris"
    )
    summary = f"{len(sources)}/{len(FIELDS)} sources · {stamp}. "
    if not complete:
        summary += "Verification incomplete. "
    if status in (
        "Conflicting catalog labels",
        "Catalog integrity failure",
        "Eclipsing binary alias",
        "Eclipsing binary ephemeris",
        "Possible planet alias",
        "Known planet ephemeris",
        "False-positive or false-alarm label",
    ):
        summary += f"{status}. "
    if alias:
        summary += "Harmonic overlap. "
    summary += "Check host aliases, integer multiples and literature manually. Novelty remains unknown."
    return clear_period, summary


def _uncertainty(signal, fit):
    err = signal.get("formal_depth_error_percent")
    known = _finite(err) and err > 0
    detail = (
        f"Formal BLS depth error {err * 10000:.2f} ppm. "
        if known
        else "Formal depth error unavailable. "
    )
    detail += "Missing BLS period, epoch and width uncertainties. "
    bootstrap = fit.get("bootstrap") or {}
    percentiles = bootstrap.get("percentiles") or {}
    fields = ("period_d", "epoch_bjd_tdb", "duration_h", "depth_percent")
    accepted = bootstrap.get("accepted")
    if (
        type(accepted) is int
        and accepted > 0
        and all(
            isinstance(values := percentiles.get(k), list)
            and len(values) == 3
            and all(map(_finite, values))
            and 0 < values[0] <= values[1] <= values[2]
            for k in fields
        )
    ):
        detail += f"{accepted} separate physical-fit bootstrap draws give conditional intervals only."
    else:
        detail += "No complete physical-fit interval set attached."
    return "review" if known else "missing", detail


def _projections(signal, ref, boundary):
    """Return three future complete boxes. Never propagate unmeasured errors."""
    epoch, period = signal["epoch_bjd_tdb"], signal["period_d"]
    half = signal["duration_h"] / 48
    events = signal.get("sampled_events") or []
    baseline = signal.get("baseline_d")
    if not _finite(baseline) or baseline <= 0 or len(events) < 3:
        return [], "Insufficient baseline or sampled events."
    last = None
    for event in events:
        if not isinstance(event, dict):
            return [], "Invalid event record."
        btjd = event.get("btjd")
        points = event.get("points")
        if not _finite(btjd) or type(points) is not int or points < 3:
            return [], "Insufficient event coverage."
        mid = BTJD_ZERO + btjd
        if not (epoch - 1e-7 <= mid <= boundary and (last is None or mid > last)):
            return [], "Inconsistent event order, epoch or assessment date."
        if abs(math.remainder(mid - epoch, period)) > 1e-7:
            return [], "Sampled BTJD centres disagree with the BLS ephemeris."
        last = mid
    first = math.floor((boundary + half - epoch) / period)
    if epoch + first * period - half <= boundary:
        first += 1
    windows = []
    for cycle in range(first, first + 3):
        centre = epoch + cycle * period
        windows.append(
            dict(
                epoch_bjd_tdb=centre,
                start_bjd_tdb=centre - half,
                end_bjd_tdb=centre + half,
                cycle=cycle,
            )
        )
    # Compare the same cycle in the pinned linear reference. A model
    # difference is a warning only, never an uncertainty or a correction.
    p = ref["period_d"]
    anchor = round((epoch - ref["epoch_bjd_tdb"]) / p)
    reference = ref["epoch_bjd_tdb"] + (anchor + first) * p
    shift = abs(windows[0]["epoch_bjd_tdb"] - reference) * 24
    age = boundary - last
    detail = "Stale extrapolation. " if age > baseline else ""
    detail += (
        f"{age:.1f} d since the last sampled box. First centre differs by {shift:.2f} h "
        "from the pinned linear reference. Illustrative BLS widths only. "
        "Refit and test timing variations before scheduling. Timing uncertainty, visibility and site UTC times are unavailable."
    )
    return windows, detail


def assess(report: dict, as_of: float) -> dict:
    """Inspect an API report without reading private notes or changing any records."""
    if not _finite(as_of) or not 0 <= as_of < 4102444800:  # 2100-01-01
        raise ValueError("Expected Unix seconds in the supported Earth ephemeris range")
    checks = []

    def add(key, label, state, detail):
        checks.append(dict(key=key, label=label, state=state, detail=detail))

    ref = report.get("reference") or {}
    signal = report.get("signal") or {}
    control = report.get("sample") == "development control"
    add(
        "scope",
        "Research scope",
        "blocked",
        "Known development control. Excluded from new candidate submission."
        if control
        else "Outside the approved TESS development controls.",
    )

    host = report.get("host") or {}
    tic, ra, dec = report.get("tic"), host.get("RA_OBJ"), host.get("DEC_OBJ")
    identified = (
        type(tic) is int
        and tic > 0
        and host.get("TICID") == tic
        and _finite(ra)
        and _finite(dec)
        and 0 <= ra < 360
        and -90 <= dec <= 90
    )
    add(
        "target",
        "TESS target",
        "present" if identified else "missing",
        f"TIC {tic} · RA {ra:.6f}° · Dec {dec:.6f}°."
        if identified
        else "Check the TIC identity and FITS coordinates.",
    )

    p, t0, d, depth = (
        signal.get(k)
        for k in ("period_d", "epoch_bjd_tdb", "duration_h", "depth_percent")
    )
    valid = (
        all(map(_finite, (p, t0, d, depth)))
        and GRID["low_d"] <= p <= GRID["high_d"]
        and BTJD_ZERO < t0 < 2500000
        and 0 < d < p * 24
        and 0 < depth < 100
    )
    add(
        "parameters",
        "BLS measurements",
        "present" if valid else "blocked",
        f"{p:.8f} d period · {t0:.7f} BJD TDB epoch · {depth * 10000:.1f} ppm depth · {d:.3f} h box width."
        if valid
        else "Missing, implausible or out-of-grid TESS period, epoch, depth or width.",
    )
    add(
        "uncertainties", "Uncertainties", *_uncertainty(signal, report.get("fit") or {})
    )

    catalog_ok, detail = _catalog(report.get("catalog") or {}, as_of)
    add("catalog", "Catalog checks", "review" if catalog_ok else "blocked", detail)

    diagnostics = report.get("diagnostics") or {}
    count, total = diagnostics.get("supported"), diagnostics.get("windows")
    sampled = type(count) is int and type(total) is int and 0 <= count <= total
    coverage = (
        f"{count}/{total} windows have centre and shoulder coverage. "
        if sampled
        else "Coverage unavailable. "
    )
    tls = report.get("tls") or {}
    agreement = tls.get("agreement") == "period and timing consistent"
    coverage += (
        "TLS agrees on shared data. " if agreement else "No TLS agreement recorded. "
    )
    flags = signal.get("flags")
    if flags:
        coverage += "BLS warnings require inspection. "
    coverage += "Shared aliases can survive both methods."
    supported = sampled and count >= 3 and agreement and flags == []
    add(
        "coverage",
        "Transit support",
        "review" if sampled and tls else "missing",
        coverage,
    )

    evidence = []
    if any(c.get("n_events", 0) > 0 for c in diagnostics.get("centroids") or []):
        evidence.append("centroids")
    if report.get("gaia"):
        evidence.append("provisional Gaia field")
    if report.get("aperture"):
        evidence.append("pixel analysis")
    add(
        "blends",
        "Contamination",
        "review" if evidence else "missing",
        (
            "Attached " + ", ".join(evidence) + ". "
            if evidence
            else "No source checks attached. "
        )
        + "Blends remain possible. Check neighbouring sources and aperture dependence.",
    )
    alt = (report.get("sensitivity") or {}).get("state") == "completed"
    add(
        "follow_up",
        "Independent follow-up",
        "missing",
        ("Alternate detrending uses the same data. " if alt else "")
        + "Independent observations are undocumented here. Verify the source and transit timing separately.",
    )

    windows = []
    timing = "Withheld for unresolved, flagged, aliased or insufficiently documented signals."
    if (
        identified
        and control
        and valid
        and supported
        and catalog_ok
        and report.get("state") == "completed"
        and report.get("outcome") == RECOVERY
        and report.get("nearest_period_ratio") == 1
        and ref.get("kind") == "planet"
        and all(
            _finite(ref.get(key)) and ref[key] > 0
            for key in ("epoch_bjd_tdb", "period_d", "duration_h", "depth_percent")
        )
        and ref["period_d"] >= GRID["low_d"]
        and isinstance(signal.get("sampled_events"), list)
        and compare(signal, ref)["outcome"] == RECOVERY
    ):
        windows, timing = _projections(signal, ref, _bjd(as_of, ra, dec))
    add("timing", "Linear projections", "review" if windows else "blocked", timing)
    add(
        "publication",
        "ExoFOP publication and access",
        "blocked",
        "Standard route requires online peer-reviewed publication, a paper URL and prior ExoFOP upload approval. "
        "Verify current rules and obtain owner approval before any external action.",
    )
    return dict(
        checks=checks,
        windows=windows,
        as_of=as_of,
        blockers=[c["detail"] for c in checks if c["state"] == "blocked"],
    )
