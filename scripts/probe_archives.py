"""Manual anonymous connectivity checks. No persistence, full downloads or discovery.

Emits JSON Lines with UTC timestamps, retrieval metadata and first row identifiers.
A returned prefix cannot certify coverage. Nonzero exit means a probe was unavailable.
"""

import csv
import hashlib
import io
import json
import time
from datetime import UTC, datetime
from urllib.parse import urlencode

import requests

MAST = "https://mast.stsci.edu/api/v0/invoke"
NEA = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync?"
FOP = "https://exofop.ipac.caltech.edu/tess/"
ARCHIVE = "https://archive.stsci.edu/"
TIC = "100100827"
LIMIT = 16384


def mast(service, columns, filters):
    body = {
        "service": service,
        "params": {
            "columns": columns,
            "filters": [{"paramName": k, "values": [v]} for k, v in filters.items()],
        },
        "format": "json",
        "pagesize": 1,
        "page": 1,
    }
    return urlencode({"request": json.dumps(body)}).encode("ascii")


def probes():
    fields = "obsid,obs_id,sequence_number,target_name,dataRights,provenance_name"
    filters = {"target_name": TIC, "obs_collection": "TESS", "provenance_name": "SPOC"}
    yield "MAST", MAST, mast("Mast.Caom.Filtered", fields, filters), fields
    yield (
        "TIC",
        MAST,
        mast("Mast.Catalogs.Filtered.Tic", "c.*", {"ID": TIC}),
        ("ID,version,GAIA,ra,dec,rad,Tmag,disposition"),
    )
    for table, columns, condition in [
        (
            "ps",
            (
                "pl_name,hostname,tic_id,gaia_dr3_id,ra,dec,pl_orbper,pl_tranmid,"
                "pl_trandur,rowupdate"
            ),
            "pl_name='WASP-18 b' and default_flag=1",
        ),
        (
            "toi",
            "tid,toi,tfopwg_disp,pl_orbper,pl_tranmid,pl_trandurh,pl_trandep",
            "tid=100100827",
        ),
        ("FP", "tid,toi,tfopwg_disp,pl_orbper", "tfopwg_disp='FP'"),
    ]:
        source = "toi" if table == "FP" else table
        query = f"select top 1 {columns} from {source} where {condition}"
        yield table, NEA + urlencode({"query": query, "format": "csv"}), None, columns
    yield (
        "ExoFOP TOI",
        FOP + "download_toi.php?toi=185.01&output=csv",
        None,
        ("TIC ID,TOI,TFOPWG Disposition,Epoch (BJD),Period (days),Duration (hours)"),
    )
    yield (
        "CTOI",
        FOP + "download_ctoi.php?ctoi=160363.01&output=csv",
        None,
        (
            "TIC ID,CTOI,Promoted to TOI,Transit Epoch (BJD),Period (days),Duration (hrs)"
        ),
    )
    fields = "source_id,ra,dec,ref_epoch,pmra,pmdec,phot_g_mean_mag,parallax,ruwe"
    params = {
        "REQUEST": "doQuery",
        "LANG": "ADQL",
        "FORMAT": "csv",
        "QUERY": f"select {fields} from gaiadr3.gaia_source where source_id=4955371367334610048",
    }
    url = "https://gea.esac.esa.int/tap-server/tap/sync?" + urlencode(params)
    yield "Gaia DR3", url, None, fields
    yield (
        "TCE",
        ARCHIVE
        + ("missions/tess/catalogs/tce/tess2018206190142-s0001-s0001_dvr-tcestats.csv"),
        None,
        "tceid,ticid,tce_period,tce_time0bt,tce_duration",
    )
    yield (
        "TESS-EBs",
        ARCHIVE
        + ("hlsps/tess-ebs/hlsp_tess-ebs_tess_lcf-ffi_s0001-s0026_tess_v1.0_cat.csv"),
        None,
        "tess_id,signal_id,bjd0,period,period_uncert,sectors",
    )
    yield (
        "DIAmante",
        ARCHIVE
        + ("hlsps/diamante/hlsp_diamante_tess_lightcurve_catalog_tess_v2_cat.csv"),
        None,
        "ticID,gaiaDR2id,gaiaDR3id,t0Fit,periodBLS,periodLin,duration",
    )
    yield (
        "TT9",
        (
            "https://vizier.cds.unistra.fr/viz-bin/asu-tsv?-source=J/MNRAS/513/102&-out.max=1"
        ),
        None,
        "TIC,TOI",
    )
    yield (
        "ADS",
        "https://api.adsabs.harvard.edu/v1/search/query?q=title%3ATESS&rows=1",
        None,
        "bibcode",
    )


def first_row(name, text):
    if name in ("MAST", "TIC"):
        payload = json.loads(text)
        if payload["status"] != "COMPLETE":
            raise ValueError("Incomplete MAST response")
        return payload["data"][0]
    if name == "ADS":
        return json.loads(text)["response"]["docs"][0]
    if name == "TT9":
        lines = (line for line in text.splitlines() if line and line[0] not in "#-")
        return next(csv.DictReader(lines, delimiter="\t"))
    if name == "TCE":
        text = text[text.index("tceid,") :]
    return next(csv.DictReader(io.StringIO(text)))


def main():
    failures = 0
    for name, url, body, fields in probes():
        result = {"source": name, "utc": datetime.now(UTC).isoformat(), "url": url}
        headers = {
            "User-Agent": "ExoSeeker/0.1 (archive probe)",
            "Accept-Encoding": "identity",
        }
        if body:
            result["body"] = body.decode("ascii")
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        try:
            with requests.Session() as session:
                session.trust_env = False  # always anonymous, ignore .netrc
                with session.request(
                    "POST" if body else "GET",
                    url,
                    data=body,
                    headers=headers,
                    timeout=20,
                    stream=True,
                    allow_redirects=False,
                ) as response:
                    result.update(
                        http=response.status_code,
                        last_modified=response.headers.get("Last-Modified"),
                    )
                    if response.status_code != 200:
                        raise ValueError("Expected HTTP 200")
                    if (
                        response.headers.get("Content-Encoding", "identity")
                        != "identity"
                    ):
                        raise ValueError("Unexpected encoding")
                    raw = bytearray()
                    for chunk in response.iter_content(chunk_size=4096):
                        raw.extend(chunk)
                        if len(raw) >= LIMIT:
                            break
                    prefix = bytes(raw[:LIMIT])
                    result.update(
                        sampled_bytes=len(prefix),
                        prefix_sha256=hashlib.sha256(prefix).hexdigest(),
                    )
            row = first_row(name, prefix.decode("utf-8-sig"))
            result["sample"] = {key: row[key] for key in fields.split(",")}
            if not result["sample"][fields.split(",")[0]]:
                raise ValueError("Empty identifier")
            result["status"] = "sampled"
        except (
            OSError,
            ValueError,
            IndexError,
            KeyError,
            TypeError,
            csv.Error,
            StopIteration,
        ) as error:
            result.update(status="unavailable", error=f"{type(error).__name__} {error}")
            failures += 1
        print(json.dumps(result), flush=True)
        time.sleep(1)
    return int(failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
