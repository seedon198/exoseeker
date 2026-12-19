"""Archive ephemeris checks on completed TESS controls, independent of detection."""

import csv
import hashlib
import io
import json
import math
import time
from pathlib import Path
from urllib.parse import urlencode

import requests

from .pipeline import CONTROLS
from .store import encode, identity, sha

TAP = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync?"
HLSP = "https://archive.stsci.edu/hlsps/"
FILES = {
    "TESS-EBs": HLSP
    + "tess-ebs/hlsp_tess-ebs_tess_lcf-ffi_s0001-s0026_tess_v1.0_cat.csv",
    "CTOI": "https://exofop.ipac.caltech.edu/tess/json/ctois.csv",
    "DIAmante": HLSP + "diamante/hlsp_diamante_tess_lightcurve_catalog_tess_v2_cat.csv",
}
TIMING = "pl_orbper,pl_orbpererr1,pl_orbpererr2,pl_orbperlim,pl_tranmid,pl_tranmiderr1,pl_tranmiderr2,pl_tranmidlim"
# First field is the host identifier. Only project fields needed for the study.
FIELDS = {
    "PS": f"tic_id,pl_name,gaia_dr3_id,default_flag,pl_tsystemref,pl_trandur,{TIMING},rowupdate,pl_refname",
    "TOI": f"tid,toi,tfopwg_disp,pl_trandurh,{TIMING},rowupdate",
    "TESS-EBs": "tess_id,signal_id,period,period_uncert,bjd0,bjd0_uncert,date_modified,sectors",
    "CTOI": "TIC ID,CTOI,Promoted to TOI,TFOPWG Disposition,Transit Epoch (BJD),Transit Epoch (BJD) err,Period (days),Period (days) Error,Duration (hrs),CTOI Lastmod",
    "DIAmante": "ticID,gaiaDR3id,t0Fit,t0FitErr,periodBLS,duration,t0Lin,t0LinErr,periodLin,periodLinErr",
}
RULES = {
    "revision": 1,
    "ratios": [0.5, 1, 2],
    "relative_tolerance": 0.002,
    "minimum_windows": 3,
    "minimum_fraction": 0.8,
}
LIMIT = 4 * 1024 * 1024
# A change under a version-specific filename warrants reviewing the release.
RELEASE_PINS = {
    "TESS-EBs": "97e81f6c01716a431379ab6bd37d1182b611a485107110e0eba830f817ba7a8f",
    "DIAmante": "94aeeeda2587e766f99febb159fbbcec382b378d6500096edd1102fddafd9934",
}


def _url(source, tics):
    if source in FILES:
        return FILES[source]
    ids = ",".join(f"'TIC {i}'" if source == "PS" else str(i) for i in tics)
    key = FIELDS[source].split(",")[0]
    query = (
        f"select top 501 {FIELDS[source]} from {source.lower()} where {key} in ({ids})"
    )
    return TAP + urlencode(dict(query=query, format="csv"))


def _number(value):
    if not value:
        return None
    n = float(value)
    if not math.isfinite(n) or abs(n) > 1e8:
        raise ValueError("Invalid catalog number")
    return n


def _error(row, *keys):
    values = [_number(row[k]) for k in keys]
    return None if None in values else max(abs(n) for n in values)


def _normalize(source, row, tic):
    """Preserve raw records alongside explicitly normalized matching quantities."""
    item = {"tic": tic, "row": row}
    if source in ("PS", "TOI"):
        ps = source == "PS"
        clock = row["pl_tsystemref"] if ps else "BJD (scale unspecified)"
        period = _number(row["pl_orbper"]) if row["pl_orbperlim"] == "0" else None
        epoch = (
            _number(row["pl_tranmid"])
            if row["pl_tranmidlim"] == "0" and (not ps or clock == "BJD-TDB")
            else None
        )
        yield dict(
            item,
            name=row["pl_name"] if ps else "TOI " + row["toi"],
            disposition="PS" if ps else row["tfopwg_disp"],
            period_d=period,
            epoch_bjd=epoch,
            clock=clock,
            period_error=_error(row, "pl_orbpererr1", "pl_orbpererr2"),
            epoch_error=_error(row, "pl_tranmiderr1", "pl_tranmiderr2"),
            duration_h=_number(row["pl_trandur" if ps else "pl_trandurh"]),
        )
    elif source == "TESS-EBs":
        epoch = _number(row["bjd0"])
        yield dict(
            item,
            name=f"TIC {tic} signal " + row["signal_id"],
            disposition="EB",
            period_d=_number(row["period"]),
            period_error=_error(row, "period_uncert"),
            epoch_bjd=2457000 + epoch if epoch is not None else None,
            clock="BTJD assumed",
            epoch_error=_error(row, "bjd0_uncert"),
            duration_h=None,
        )
    elif source == "CTOI":
        yield dict(
            item,
            name="CTOI " + row["CTOI"],
            disposition=row["TFOPWG Disposition"],
            period_d=_number(row["Period (days)"]),
            period_error=_error(row, "Period (days) Error"),
            epoch_bjd=_number(row["Transit Epoch (BJD)"]),
            clock="BJD (scale unspecified)",
            epoch_error=_error(row, "Transit Epoch (BJD) err"),
            duration_h=_number(row["Duration (hrs)"]),
        )
    elif source == "DIAmante":
        for model, t0 in (("Lin", "t0Lin"), ("BLS", "t0Fit")):
            epoch = _number(row[t0])
            dur = _number(row["duration"])
            yield dict(
                item,
                name=f"TIC {tic} {model}",
                disposition="DIAmante",
                period_d=_number(row["period" + model]),
                period_error=_error(row, "periodLinErr") if model == "Lin" else None,
                epoch_bjd=2457000 + epoch if epoch is not None else None,
                clock="BTJD",
                epoch_error=_error(row, t0 + "Err"),
                duration_h=24 * dur if dur else None,
            )


def _parse(source, tics, raw):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
    header = reader.fieldnames or []
    fields = FIELDS[source].split(",")
    if len(header) != len(set(header)) or set(fields) - set(header):
        raise ValueError("Unexpected catalog schema")
    selected = []
    count = 0
    for count, row in enumerate(reader, 1):
        if None in row or None in row.values() or count > 50000:
            raise ValueError("Ragged or oversized catalog")
        if source not in FILES and count > 500:
            raise ValueError("TAP result exceeded row limit")
        host = row[fields[0]].strip()
        tic = int(host.removeprefix("TIC ") if source == "PS" else host)
        if tic not in tics:
            if source not in FILES:
                raise ValueError("TAP returned an unexpected host")
            continue
        projected = {k: row[k].strip() for k in fields}
        for item in _normalize(source, projected, tic):
            if (
                len(item["name"]) > 160
                or not item["name"]
                or len(item["disposition"]) > 80
            ):
                raise ValueError("Invalid catalog label")
            selected.append(item)
        if len(selected) > 500:
            raise ValueError("Too many catalog associations")
    if source in FILES and not count:
        raise ValueError("Empty static catalog")
    return selected, count


def _collect(store, source, tics):
    url = _url(source, tics)
    info = dict(
        url=url, tics=tics, fields=FIELDS[source], accessed=time.time(), source=source
    )
    headers = {
        "Accept-Encoding": "identity",
        "User-Agent": "ExoSeeker/0.1 (TESS controls)",
    }
    cached = None
    if source in FILES:
        with store.db() as db:
            cached = db.execute(
                """SELECT id,provenance,records FROM catalog_snapshots
                WHERE source=? AND error IS NULL ORDER BY accessed DESC LIMIT 1""",
                (source,),
            ).fetchone()
        if cached:
            previous = json.loads(cached["provenance"])
            if (
                previous["tics"] == tics
                and previous["url"] == url
                and previous.get("etag")
                and previous["fields"] == FIELDS[source]
                and previous.get("module_sha256") == sha(Path(__file__))
                and previous.get("sha256")
                == RELEASE_PINS.get(source, previous.get("sha256"))
            ):
                headers["If-None-Match"] = previous["etag"]
    with requests.Session() as client:
        client.trust_env = False
        with client.get(
            url, headers=headers, allow_redirects=False, stream=True, timeout=(5, 12)
        ) as resp:
            info["http"] = resp.status_code
            if resp.status_code == 304 and cached and "If-None-Match" in headers:
                records = json.loads(cached["records"])
                if identity(records) != previous["records_sha256"]:
                    raise ValueError("Cached snapshot checksum mismatch")
                return previous | info | {"revalidated": cached["id"]}, records
            if resp.status_code != 200:
                raise ValueError(f"HTTP {resp.status_code}")
            if resp.headers.get("Content-Encoding", "identity") != "identity":
                raise ValueError("Unexpected Content-Encoding")
            raw = bytearray()
            start = time.monotonic()
            for chunk in resp.iter_content(65536):
                raw.extend(chunk)
                if len(raw) > LIMIT or time.monotonic() - start > 20:
                    raise ValueError("Catalog exceeded response budget")
            if int(resp.headers.get("Content-Length", len(raw))) != len(raw):
                raise ValueError("Incomplete catalog response")
            info.update(
                etag=resp.headers.get("ETag"),
                last_modified=resp.headers.get("Last-Modified"),
                sha256=hashlib.sha256(raw).hexdigest(),
                bytes=len(raw),
            )
    if source in RELEASE_PINS and info["sha256"] != RELEASE_PINS[source]:
        raise ValueError("Versioned release checksum changed")
    records, count = _parse(source, tics, raw)
    info.update(rows=count, records_sha256=identity(records))
    return info, records


def _match(signal, record, source):
    """Compare each sampled window to a predicted primary or, for EBs, secondary."""
    p = record["period_d"]
    windows = signal["sampled_events"]
    result = dict(
        name=record["name"],
        disposition=record["disposition"],
        period_d=p,
        clock=record["clock"],
        record=identity(record),
        windows=len(windows),
        ratio=None,
        overlap=None,
        assessment="missing period",
    )
    if p is None or p < 1e-6:
        return result
    ratio = min(RULES["ratios"], key=lambda r: abs(signal["period_d"] / p - r))
    relative = signal["period_d"] / (p * ratio) - 1
    result.update(ratio=ratio, period_relative=relative)
    if abs(relative) > RULES["relative_tolerance"]:
        return result | {"assessment": "different period"}
    epoch = record["epoch_bjd"]
    if not epoch or not 2_000_000 < epoch < 3_000_000 or not windows:
        return result | {"assessment": "timing uncertain"}
    dur = record["duration_h"] or signal["duration_h"]
    width = (signal["duration_h"] + dur) / 48
    ep, pp = record["epoch_error"], record["period_error"]
    errors = []
    offsets = []
    for event in windows:
        dt = event["btjd"] + 2457000 - epoch
        n = round(dt * 2 / p) / 2 if source == "TESS-EBs" else round(dt / p)
        offsets.append(abs(dt - n * p))
        if ep is not None and pp is not None:
            errors.append(math.hypot(ep, n * pp))
    overlap = sum(delta <= width for delta in offsets)
    result.update(
        overlap=overlap,
        max_offset_min=max(offsets) * 1440,
        max_projected_error_min=max(errors) * 1440 if errors else None,
    )
    # Large ephemeris uncertainty cannot convert a discrepancy into a match.
    if width >= p / 4 or (errors and max(errors) > width):
        return result | {"assessment": "timing uncertain"}
    if overlap >= max(
        RULES["minimum_windows"], RULES["minimum_fraction"] * len(windows)
    ):
        return result | {
            "assessment": "ephemeris overlap" if ratio == 1 else "harmonic overlap"
        }
    return result | {"assessment": "insufficient event agreement"}


def _summarize(tic, signal, snapshots):
    checks = []
    hits = []
    for source, (key, records, error) in snapshots.items():
        # Archive PS often publishes many solutions per object. Retain all rows
        # in the snapshot, displaying the most concordant assessment per label.
        groups = {}
        for r in records:
            if r["tic"] == tic:
                m = _match(signal, r, source)
                groups.setdefault((m["name"], m["disposition"]), []).append(m)
        best = []
        for options in groups.values():
            m = max(
                options,
                key=lambda m: (
                    m["assessment"].endswith("overlap"),
                    m["overlap"] or 0,
                    -abs(m.get("period_relative", math.inf)),
                    m["record"],
                ),
            )
            best.append(m | {"solutions": len(options)})
            if m["assessment"].endswith("overlap"):
                hits.append((source, m))
        checks.append(dict(source=source, snapshot=key, error=error, matches=best))
    planet = any(
        source == "PS" or m["disposition"] in ("KP", "CP") for source, m in hits
    )
    eb = any(source == "TESS-EBs" for source, _ in hits)
    fp = any(m["disposition"] in ("FP", "FA") for _, m in hits)
    if any(c["error"] for c in checks):
        status = "Incomplete verification"
    elif planet and (eb or fp):
        status = "Conflicting catalog labels"
    elif eb:
        status = (
            "Eclipsing binary alias"
            if any(s == "TESS-EBs" and m["ratio"] != 1 for s, m in hits)
            else "Eclipsing binary ephemeris"
        )
    elif planet:
        status = (
            "Known planet ephemeris"
            if any(
                m["ratio"] == 1 and (s == "PS" or m["disposition"] in ("KP", "CP"))
                for s, m in hits
            )
            else "Possible planet alias"
        )
    elif fp:
        status = "False-positive or false-alarm label"
    else:
        status = "Catalog overlap" if hits else "No conclusive overlap"
    return dict(status=status, novelty="not established", checks=checks, rules=RULES)


def refresh(store):
    """Append a dated cross-check for completed control reports only."""
    with store.db() as db:
        runs = db.execute("""SELECT r.id,j.tic,m.comparison FROM runs r JOIN jobs j USING(id)
            JOIN dependencies d ON d.child=r.id AND d.position=0
            JOIN results m ON m.job=d.parent WHERE j.state='completed' AND j.stage='report'""").fetchall()
    result = dict(runs=len(runs), sources={}, errors={})
    if not runs:
        return result
    tics = sorted({r["tic"] for r in runs})
    if any(str(tic) not in CONTROLS for tic in tics):
        raise ValueError("Only validation controls are eligible")
    snapshots = {}
    module = sha(Path(__file__))
    deadline = time.monotonic() + 50
    for source in FIELDS:
        if snapshots:
            time.sleep(1)
        error = None
        try:
            if time.monotonic() > deadline:
                raise TimeoutError("Catalog batch budget exceeded")
            info, records = _collect(store, source, tics)
        except (OSError, ValueError, csv.Error) as exc:
            error = f"{type(exc).__name__}: {str(exc).split('?')[0][:160]}"
            result["errors"][source] = error
            info = dict(
                url=_url(source, tics), source=source, tics=tics, accessed=time.time()
            )
            records = []
        info["module_sha256"] = module
        key = identity([info, error])
        with store.db(True) as db:
            db.execute(
                """INSERT INTO catalog_snapshots(id,source,accessed,provenance,records,error)
                          VALUES(?,?,?,?,?,?)""",
                (key, source, info["accessed"], encode(info), encode(records), error),
            )
        snapshots[source] = (key, records, error)
        result["sources"][source] = key
    checked = time.time()
    rows = []
    for run, tic, comparison in runs:
        signal = json.loads(comparison)["signal"]
        summary = _summarize(tic, signal, snapshots)
        rows.append((identity([run, checked, summary]), run, checked, encode(summary)))
    with store.db(True) as db:
        db.executemany(
            "INSERT INTO catalog_checks(id,run,checked,summary) VALUES (?,?,?,?)", rows
        )
        db.execute(
            "INSERT INTO events(time,action,detail) VALUES (?,'catalog refresh',?)",
            (checked, encode(result)),
        )
    return result
