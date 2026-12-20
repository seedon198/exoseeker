"""Private rehearsal export. Only supplement.package may supply the evidence bytes."""

import csv
import hashlib
import html
import io
import json
import math
import re
import zipfile
import zlib
from datetime import UTC, datetime

NOTICE = (
    "Development control · Internal rehearsal only. ExoSeeker never confirms "
    "a planet. No discovery claim, external sending or publication."
)
BASE = {
    "result.json",
    "provenance.json",
    "report.md",
    "report.html",
    "diagnostics.png",
    "diagnostics.pdf",
    "lightcurve.csv",
    "periodogram.csv",
}
SUPPLEMENT = re.compile(
    r"supplement/(?:manifest|agreement|diagnostics|catalogs/check|"
    r"(?:fits|tls|pixels|gaia|sensitivity|catalogs)/[a-f0-9]{64})\.json"
)
WINDOW = ("cycle", "start_bjd_tdb", "epoch_bjd_tdb", "end_bjd_tdb")


def _utc(value):
    return datetime.fromtimestamp(value, UTC).isoformat().replace("+00:00", "Z")


def _text(value):
    if not isinstance(value, str):
        raise ValueError("Expected a check description")
    return value


def _numeric(row, keys):
    values = {key: row[key] for key in keys}
    if any(
        type(v) not in (float, int) or not math.isfinite(v) for v in values.values()
    ):
        raise ValueError("Expected finite measurements")
    return values


def _assessment(data):
    """Only project machine-produced fields. Never serialize a case or review object."""
    revision = data["revision"]
    if (
        type(revision) is not int
        or revision < 0
        or not re.fullmatch("[0-9a-f]{64}", data["evidence_id"])
    ):
        raise ValueError("Invalid rehearsal identity")
    windows = [_numeric(row, WINDOW) for row in data["windows"]]
    for row in windows:
        if type(row["cycle"]) is not int or not (
            row["start_bjd_tdb"] < row["epoch_bjd_tdb"] < row["end_bjd_tdb"]
        ):
            raise ValueError("Invalid BLS window")
    return dict(
        revision=revision,
        evidence_id=data["evidence_id"],
        as_of_utc=_utc(data["as_of"]),
        checks=[
            {k: _text(row[k]) for k in ("key", "label", "state", "detail")}
            for row in data["checks"]
        ],
        blockers=[_text(item) for item in data["blockers"]],
        windows=windows,
    )


def _science(report, archive):
    """Bind the selected control to a single consistent scientific snapshot."""
    names = set(archive.namelist())
    if (
        not BASE <= names
        or len(names) != len(archive.infolist())
        or any(not SUPPLEMENT.fullmatch(name) for name in names - BASE)
        or archive.testzip()
    ):
        raise ValueError("Invalid evidence archive")
    result = json.loads(archive.read("result.json"))
    provenance = json.loads(archive.read("provenance.json"))
    observations = provenance["observations"]
    run = provenance["report"]
    if (
        report["state"] != "completed"
        or run != report["id"]
        or not re.fullmatch("[0-9a-f]{64}", run)
        or result["sample"] != "development control"
        or any(report[k] != result[k] for k in result)
        or type(report["tic"]) is not int
        or not observations
        or [item["SECTOR"] for item in observations] != report["sectors"]
        or any(
            type(item["TICID"]) is not int or item["TICID"] != report["tic"]
            for item in observations
        )
    ):
        raise ValueError("Mismatched development control")
    if (
        names - BASE
        and json.loads(archive.read("supplement/manifest.json"))["run"] != run
    ):
        raise ValueError("Mismatched supplements")
    catalog = None
    if "supplement/catalogs/check.json" in names:
        raw = json.loads(archive.read("supplement/catalogs/check.json"))
        catalog = raw["summary"] | {"checked": raw["checked"]}
    if report.get("catalog") != catalog:
        raise ValueError("Catalog changed before export")
    stages = list(provenance["stages"].values())
    products = []
    prep = []
    for stage in stages:
        spec = stage["spec"]
        if spec["stage"] == "download":
            products.append(spec["config"])
        if spec["stage"] == "preprocess" and spec["config"] not in prep:
            prep.append(spec["config"])
    if not prep or sorted(p["sector"] for p in products) != sorted(report["sectors"]):
        raise ValueError("Missing product or preprocessing metadata")
    (search,) = [stage for stage in stages if stage["spec"]["stage"] == "search"]
    env = search["environment"]
    return dict(
        run=run,
        tic=observations[0]["TICID"],
        observations=observations,
        result=result,
        products=sorted(products, key=lambda item: item["sector"]),
        preprocessing=prep,
        search=search["spec"]["config"],
        pipeline=env["pipeline"],
        astropy=env["dependencies"]["astropy"],
        catalog=catalog,
    )


def verify(report: dict, evidence: bytes) -> None:
    """Reject mismatched controls before review, annotation or export."""
    try:
        with zipfile.ZipFile(io.BytesIO(evidence)) as archive:
            _science(report, archive)
    except (TypeError, IndexError, KeyError, zipfile.BadZipFile, zlib.error) as exc:
        raise ValueError("Invalid rehearsal evidence") from exc


def _catalog(catalog):
    if not catalog:
        yield "No catalog assessment is available."
        return
    yield f"Catalog assessment on {_utc(catalog['checked'])} — {catalog['status']}."
    for row in catalog["checks"]:
        detail = "unavailable"
        if not row["error"]:
            matches = (f"{m['name']} ({m['assessment']})" for m in row["matches"])
            detail = ", ".join(matches) or "no match under the saved criteria"
        yield f"{row['source']} — {detail}"


def _sections(data):
    result = data["result"]
    s, ref = result["signal"], result["reference"]
    assessment = data["assessment"]
    host = data["observations"][0]
    sectors = ("sector " if len(data["observations"]) == 1 else "sectors ") + ", ".join(
        str(o["SECTOR"]) for o in data["observations"]
    )
    yield (
        "Abstract",
        [
            f"We tested recovery of {ref['name']} in TESS {sectors}. "
            f"The control outcome was “{result['outcome']}”. "
            f"The strongest box fit has period {s['period_d']:.9f} d and depth "
            f"{s['depth_percent']:.6f}%. This selected target cannot establish a survey yield."
        ],
    )
    grid = data["search"]
    yield (
        "Observations and methods",
        [
            f"The first SPOC product gives RA {host['RA_OBJ']:.7f}° and Dec {host['DEC_OBJ']:.7f}°. "
            f"The search used {s['points']:,} selected samples spanning {s['baseline_d']:.4f} d.",
            *[
                f"We selected finite {p['flux']} with positive errors and QUALITY = {p['quality']}. "
                f"We split gaps over {p['gap_d']} d and divided flux and errors by a running median "
                f"with nominal width {p['window_d']} d per sector."
                for p in data["preprocessing"]
            ],
            f"We used weighted Box Least Squares (BLS) in Astropy {data['astropy']} "
            f"over {grid['low_d']}–{grid['high_d']} d, refining the maximum likelihood peak. "
            "The search always selects a peak. The reported signal-to-noise ratio "
            "assumes white noise and omits trend uncertainty and search trials.",
        ],
    )
    yield (
        "Measurements and reference comparison",
        [
            f"The BLS epoch is {s['epoch_bjd_tdb']:.7f} BJD TDB. "
            f"The fitted box width is {s['duration_h']:.3f} h. The formal depth error is "
            f"{s['formal_depth_error_percent']:.6f} percentage points. "
            f"Formal signal-to-noise is {s['white_noise_snr']:.2f}. "
            f"{len(s['sampled_events'])} predicted windows contain at least three samples each. "
            "These counts describe coverage only.",
            f"The reference period is {ref['period_d']:.9f} d at epoch "
            f"{ref['epoch_bjd_tdb']:.7f} BJD TDB. Of 0.5, 1 and 2, the nearest period "
            f"ratio is {result['nearest_period_ratio']}. "
            f"The phase offset modulo the reference period is {result['residuals']['epoch_minutes']:+.2f} min."
            + (
                " The TESS-EBs time offset assumes BTJD." if ref["kind"] == "EB" else ""
            ),
        ],
    )
    depths = ", ".join(
        "unknown" if v is None else f"{v:.6f}%" for v in s["odd_even_secondary_percent"]
    )
    yield (
        "False positives and catalog checks",
        [
            f"Odd, even and half-phase depths are {depths}, respectively. "
            f"BLS warnings recorded — {', '.join(s['flags']) or 'none'}. "
            "An unflagged signal can still be an eclipse, stellar variability or an instrumental artifact.",
            *_catalog(data["catalog"]),
            "Catalog coverage is incomplete. Missing matches cannot establish novelty. "
            "Shared observations can lead multiple methods to recover the same alias.",
        ],
    )
    yield (
        "Evidence review",
        [f"{c['label']} · {c['state']} — {c['detail']}" for c in assessment["checks"]],
    )
    covered = {c["detail"] for c in assessment["checks"]}
    yield (
        "Limitations and independent checks",
        [
            *(reason for reason in assessment["blockers"] if reason not in covered),
            "Review individual events, harmonics, gaps and filter sensitivity. "
            "Check centroid motion, difference images and neighboring sources for blending. "
            "Reconcile conflicting labels against the literature. "
            "An independent light curve and an updated ephemeris with uncertainties "
            "would be needed for timing work.",
            (
                "The attached windows extrapolate the linear BLS fit in BJD TDB. "
                "They omit uncertainty growth, visibility and timing variations. "
                "Do not use them to schedule observations."
                if assessment["windows"]
                else "No prospective timing windows were generated."
            ),
        ],
    )
    yield (
        "Sources and reproducibility",
        [
            f"{ref['name']} · {ref['snapshot']} · {ref['source']}",
            "Kovács et al. (2002), A&A 391, 369–377. https://doi.org/10.1051/0004-6361:20020802",
            "ExoFOP-TESS, published candidate guidelines and the August 19, 2026 notice. "
            "Accessed 2026-12-20. Recheck policy before relying on this draft. "
            "https://exofop.ipac.caltech.edu/tess/candidate_help.php · https://exofop.ipac.caltech.edu/tess/",
            *[f"MAST · {p['name']} · SHA-256 {p['sha256']}" for p in data["products"]],
            f"ExoSeeker {data['pipeline']} · run {data['run']}. "
            "See provenance.json in evidence.zip for stage configurations, input URLs and software hashes.",
            f"Evidence archive SHA-256 {data['evidence_sha256']}",
        ],
    )


def _manuscript(data):
    title = f"TESS recovery test · TIC {data['tic']}"
    assessment = data["assessment"]
    stamp = (
        f"Case revision {assessment['revision']} · Assessed {assessment['as_of_utc']}"
    )
    caption = (
        "Figure 1. Development control. PDCSAP flux, detrended flux, "
        "phase fold with BLS box, and coarse likelihood periodogram."
    )
    md = [f"# {title}", f"**{NOTICE}**", stamp]
    page = [
        f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src 'self' file:">
<title>{title}</title><style>
body{{background:#000;color:#ede9e1;max-width:46rem;padding:2rem 5%;margin:auto;
font:1rem/1.6 system-ui,sans-serif;overflow-wrap:anywhere}}
h1,h2{{line-height:1.2;break-after:avoid}}h2{{margin-top:2rem}}
strong,figcaption{{color:#ff723c}}figure{{margin:2rem auto;break-inside:avoid}}
img{{width:100%}}@media print{{body,strong,figcaption{{background:white;color:black}}}}
</style><body><h1>{title}</h1><strong>{NOTICE}</strong><p>{stamp}</p>"""
    ]
    for heading, paragraphs in _sections(data):
        md.append(f"## {heading}")
        page.append(f"<h2>{heading}</h2>")
        for text in paragraphs:
            safe = " ".join(text.split())
            page.append(f"<p>{html.escape(safe)}</p>")
            safe = safe.replace("<", "&lt;").replace(">", "&gt;")
            md.append(re.sub(r"([\\`*[\]~|])", r"\\\1", safe))
        if heading.startswith("Measurements"):
            md.append(f"![{caption}](diagnostics.png)")
            page.append(
                f'<figure><img src="diagnostics.png" alt="{caption}"><figcaption>{caption}</figcaption></figure>'
            )
    page.append("</body></html>")
    return "\n\n".join(md) + "\n", "\n".join(page)


def _csv(columns, rows):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(("sample", *columns))
    for row in rows:
        writer.writerow(("development control", *_numeric(row, columns).values()))
    return out.getvalue().encode()


def build(report: dict, assessment: dict, evidence: bytes) -> bytes:
    """Create a deterministic, offline rehearsal from a verified scientific package."""
    try:
        with zipfile.ZipFile(io.BytesIO(evidence)) as archive:
            data = _science(report, archive)
            files = {
                name: archive.read(name)
                for name in ("diagnostics.png", "diagnostics.pdf")
            }
        data.update(
            schema="exoseeker.dossier.v1",
            notice=NOTICE,
            assessment=_assessment(assessment),
            evidence_sha256=hashlib.sha256(evidence).hexdigest(),
        )
        markdown, page = _manuscript(data)
        files.update(
            {
                "manuscript.md": markdown.encode(),
                "manuscript.html": page.encode(),
                "evidence.zip": evidence,
                "dossier.json": json.dumps(
                    data, sort_keys=True, indent=2, allow_nan=False
                ).encode(),
                "sampled_events.csv": _csv(
                    ("btjd", "points"), data["result"]["signal"]["sampled_events"]
                ),
                "windows.csv": _csv(WINDOW, data["assessment"]["windows"]),
            }
        )
    except (
        KeyError,
        TypeError,
        IndexError,
        OverflowError,
        zipfile.BadZipFile,
        zlib.error,
    ) as exc:
        raise ValueError("Incomplete rehearsal evidence") from exc
    files["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(files[name]).hexdigest()}  {name}\n" for name in sorted(files)
    ).encode()
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, payload in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name), payload)
    return out.getvalue()
