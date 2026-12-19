"""Optional, offline-from-the-worker Gaia DR3 environment check for TESS controls."""

import argparse
import csv
import hashlib
import io
import math
import os
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

import astropy
import astropy.units as u
import requests
from astropy.coordinates import SkyCoord
from astropy.time import Time

from exoseeker.pipeline import CONTROLS
from exoseeker.science import validate
from exoseeker.store import encode, sha, sync_dir

ROOT = Path(__file__).resolve().parents[1]
URL = "https://gea.esac.esa.int/tap-server/tap/sync"
COLUMNS = "source_id,ref_epoch,ra,dec,pmra,pmdec,phot_g_mean_mag,ruwe,duplicated_source"
CONE_ARCSEC = 120
RADIUS_ARCSEC = 90
HOST_ARCSEC = 3
MAX_BYTES = 1024 * 1024


def fetch(ra, dec):
    query = (
        f"SELECT TOP 501 {COLUMNS} FROM gaiadr3.gaia_source WHERE "
        f"1=CONTAINS(POINT('ICRS',ra,dec),CIRCLE('ICRS',{ra},{dec},{CONE_ARCSEC / 3600:.12f}))"
    )
    params = dict(REQUEST="doQuery", LANG="ADQL", FORMAT="csv", QUERY=query)
    with requests.Session() as client:
        client.trust_env = False
        headers = {
            "User-Agent": "ExoSeeker/0.1 (validation controls)",
            "Accept-Encoding": "identity",
        }
        with client.get(
            URL,
            params=params,
            headers=headers,
            timeout=(5, 20),
            stream=True,
            allow_redirects=False,
        ) as response:
            if (
                response.status_code != 200
                or response.headers.get("Content-Encoding", "identity") != "identity"
            ):
                raise ValueError(
                    f"Unexpected Gaia response HTTP {response.status_code}"
                )
            data = bytearray()
            start = time.monotonic()
            for block in response.iter_content(32768):
                data.extend(block)
                if len(data) > MAX_BYTES or time.monotonic() - start > 30:
                    raise ValueError("Gaia response budget exceeded")
            if int(response.headers.get("Content-Length", len(data))) != len(data):
                raise ValueError("Incomplete Gaia response")
    return data, dict(
        url=URL,
        query=query,
        sha256=hashlib.sha256(data).hexdigest(),
        bytes=len(data),
        accessed_utc=datetime.now(UTC).isoformat(),
        catalog="Gaia DR3",
        code_sha256=sha(Path(__file__)),
        lock_sha256=sha(ROOT / "uv.lock"),
        astropy=astropy.__version__,
    )


def project(row, year):
    """Propagate over a few years on the ICRS tangent plane, preserving null PMs."""
    numbers = {
        k: float(row[k]) if row[k] else None
        for k in ("ra", "dec", "ref_epoch", "pmra", "pmdec", "phot_g_mean_mag", "ruwe")
    }
    if any(not math.isfinite(x) for x in numbers.values() if x is not None):
        raise ValueError("Nonfinite Gaia field")
    if (
        numbers["ref_epoch"] != 2016
        or numbers["ra"] is None
        or not 0 <= numbers["ra"] < 360
        or numbers["dec"] is None
    ):
        raise ValueError("Invalid Gaia position or epoch")
    position = SkyCoord(numbers["ra"], numbers["dec"], unit="deg")
    east, north = numbers["pmra"], numbers["pmdec"]
    has_pm = east is not None and north is not None
    if has_pm:
        offset = (year - numbers["ref_epoch"]) * math.hypot(east, north)
        position = position.directional_offset_by(
            math.atan2(east, north) * u.rad, offset * u.mas
        )
    return dict(
        numbers,
        source_id=row["source_id"],
        duplicated_source=row["duplicated_source"],
        propagated=has_pm,
        ra_at_epoch_deg=float(position.ra.deg),
        dec_at_epoch_deg=float(position.dec.deg),
    ), position


def inspect_field(data, ra, dec, year):
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")), strict=True)
    if reader.fieldnames != COLUMNS.split(","):
        raise ValueError("Unexpected Gaia columns")
    origin = SkyCoord(ra, dec, unit="deg")
    sources = {}
    for row in reader:
        if (
            None in row
            or None in row.values()
            or not row["source_id"].isdigit()
            or row["source_id"] in sources
        ):
            raise ValueError("Malformed Gaia record")
        if len(sources) >= 500:
            raise ValueError("Gaia row limit reached")
        item, pos = project(row, year)
        item["fits_offset_arcsec"] = float(origin.separation(pos).arcsec)
        sources[item["source_id"]] = (item, pos)
    if not sources:
        raise ValueError("Empty Gaia field")
    possible = [
        k
        for k, (item, _) in sources.items()
        if item["fits_offset_arcsec"] <= HOST_ARCSEC
    ]
    host = possible[0] if len(possible) == 1 else None
    target, center = sources[host] if host else (None, origin)
    nearby = []
    for key, (item, pos) in sources.items():
        distance = float(center.separation(pos).arcsec)
        if key != host and distance <= RADIUS_ARCSEC:
            nearby.append(dict(item, separation_arcsec=distance))
    nearby.sort(key=lambda item: (item["separation_arcsec"], item["source_id"]))
    return dict(
        target_source_id=host,
        target=target,
        neighbors=nearby,
        rows_retrieved=len(sources),
        candidate_target_ids=possible,
        center="provisional Gaia position"
        if host
        else "FITS position, host unresolved",
    )


def run(tic, objects):
    if str(tic) not in CONTROLS:
        raise ValueError("Only allowlisted validation controls")
    name, digest = next(
        (n, d) for n, d in CONTROLS[str(tic)]["products"].items() if "-s0002-" in n
    )
    path = objects / digest
    if sha(path) != digest:
        raise ValueError("Incorrect control bytes")
    metadata = validate(path, tic, 2)
    ra, dec = metadata["RA_OBJ"], metadata["DEC_OBJ"]
    jd = 2457000 + (metadata["TSTART"] + metadata["TSTOP"]) / 2
    epoch = float(Time(jd, format="jd", scale="tdb").jyear)
    data, prov = fetch(ra, dec)
    return dict(
        schema="exoseeker.gaia.v1",
        sample="development control",
        tic=tic,
        inputs=[dict(name=name, sector=2, sha256=digest)],
        provenance=prov,
        cone_arcsec=CONE_ARCSEC,
        radius_arcsec=RADIUS_ARCSEC,
        host_radius_arcsec=HOST_ARCSEC,
        epoch_jyear=epoch,
        epoch_bjd_tdb=jd,
        ra_fits_deg=ra,
        dec_fits_deg=dec,
        **inspect_field(data, ra, dec, epoch),
        completed_utc=datetime.now(UTC).isoformat(),
        limitations=[
            "Sector 2 midpoint only. Host identification provisional.",
            "Sources without both proper motions remain at the Gaia reference epoch.",
            "Gaia G is not TESS flux. No aperture, dilution or false-positive probability inferred.",
        ],
    )


def save(folder, result):
    folder.mkdir(exist_ok=True, parents=True)
    dest = folder / f"{result['tic']}.json"
    with tempfile.NamedTemporaryFile(dir=folder) as temp:
        temp.write(encode(result).encode())
        temp.flush()
        os.fsync(temp.fileno())
        os.link(temp.name, dest)
        sync_dir(folder)
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--objects", type=Path, default=ROOT / "data" / "objects")
    parser.add_argument("--output", type=Path, default=ROOT / "results" / "gaia")
    args = parser.parse_args()
    folder = args.output
    if any((folder / f"{tic}.json").exists() for tic in CONTROLS):
        folder = folder / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    failed = False
    for index, tic in enumerate(CONTROLS):
        if index:
            time.sleep(1)
        try:
            result = run(int(tic), args.objects)
            path = save(folder, result)
            print(
                path, result["target_source_id"], len(result["neighbors"]), flush=True
            )
        except (OSError, ValueError, csv.Error) as error:
            print(tic, type(error).__name__, str(error)[:160], flush=True)
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
