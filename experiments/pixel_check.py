"""Bounded Sector 2 TIC 9054370 eclipsed-light diagnostic, never discovery."""

import argparse
import hashlib
import json
import math
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import requests
from astropy.io import fits
from astropy.wcs import WCS

from exoseeker.pipeline import CONTROLS
from exoseeker.science import validate
from exoseeker.store import encode, sha, sync_dir

ROOT = Path(__file__).resolve().parents[1]
TIC = 9054370
CONTROL = CONTROLS[str(TIC)]
NAME = "tess2018234235059-s0002-0000000009054370-0121-s_tp.fits"
URL = (
    "https://stpubdata.s3.us-east-1.amazonaws.com/tess/public/tid/s0002/0000/0000/0905/4370/"
    + NAME
)
SIZE = 57038400
PIN = "37314d515617b3e436d72178d04f6e5ef883b80951aaeedf77572adb569f4b0e"
ETAG = '"a5e083ef0a9b8799a3b96989cd930f32"'
TPF = ROOT / "data" / "pixels" / NAME
REF = CONTROL["reference"]
P = REF["period_d"]
T0 = REF["epoch_bjd_tdb"] - 2457000


def verify_pixels(path):
    if path.is_symlink() or path.stat().st_size != SIZE:
        raise ValueError("Wrong pixel file size")
    with path.open("rb") as f:
        if hashlib.file_digest(f, "md5").hexdigest() != ETAG.strip('"'):
            raise ValueError("Published object ETag mismatch")
    if sha(path) != PIN:
        raise ValueError("Control SHA-256 mismatch")
    with fits.open(path, memmap=False) as h:
        h.verify("exception")
        for ext in h:
            loc = ext.fileinfo()
            # DR42 appends a zero-payload cosmic ray extension without a CHECKSUM.
            if (
                ext.name == "TARGET COSMIC RAY"
                and loc["datSpan"] == 0
                and "CHECKSUM" not in ext.header
            ):
                continue
            n = (loc["datLoc"] + loc["datSpan"] - loc["hdrLoc"]) // 4
            words = np.fromfile(path, offset=loc["hdrLoc"], count=n, dtype=">u4")
            total = int(words.sum(dtype=np.uint64))
            if (
                len(words) != n
                or "CHECKSUM" not in ext.header
                or not total
                or total % 0xFFFFFFFF
            ):
                raise ValueError("FITS HDU checksum failed")
        p = h[0].header
        if (
            p["TICID"] != TIC
            or p["SECTOR"] != 2
            or p["TELESCOP"] != "TESS"
            or p["SIMDATA"]
            or p["DATA_REL"] != 42
        ):
            raise ValueError("Unexpected pixel product")
        if h["PIXELS"].columns["FLUX"].unit != "e-/s":
            raise ValueError("Unexpected flux units")


def acquire():
    if TPF.exists():
        verify_pixels(TPF)
        return
    TPF.parent.mkdir(parents=True, exist_ok=True)
    part = TPF.with_suffix(".fits.part")
    if part.is_symlink():
        raise ValueError("Untrusted partial")
    offset = part.stat().st_size if part.exists() else 0
    if offset < SIZE:
        headers = {
            "Accept-Encoding": "identity",
            "If-Match": ETAG,
            "Range": f"bytes={offset}-",
        }
        with requests.Session() as client:
            client.trust_env = False
            with client.get(
                URL,
                headers=headers,
                allow_redirects=False,
                stream=True,
                timeout=(8, 30),
            ) as r:
                if (
                    r.status_code != 206
                    or r.headers.get("Content-Range")
                    != f"bytes {offset}-{SIZE - 1}/{SIZE}"
                    or r.headers.get("ETag") != ETAG
                    or int(r.headers.get("Content-Length", "0")) != SIZE - offset
                    or r.headers.get("Content-Encoding", "identity") != "identity"
                ):
                    raise ValueError("Unexpected range response")
                start = time.monotonic()
                with part.open("ab") as f:
                    for chunk in r.iter_content(65536):
                        if (
                            f.tell() + len(chunk) > SIZE
                            or time.monotonic() - start > 1800
                        ):
                            raise ValueError("Transfer budget exceeded")
                        f.write(chunk)
                    f.flush()
                    os.fsync(f.fileno())
    verify_pixels(part)
    os.link(part, TPF)
    sync_dir(TPF.parent)
    part.unlink()


def epochs(t, good):
    """Equal numbers of predicted primary and opposite-phase windows are not assumed."""
    for k in range(
        math.floor((t[good].min() - T0) * 2 / P),
        math.ceil((t[good].max() - T0) * 2 / P) + 1,
    ):
        dt = (t - T0 - k * P / 2) * 24
        groups = [
            good & (abs(dt) <= 0.5),
            good & (dt >= -3.5) & (dt <= -2),
            good & (dt >= 2) & (dt <= 3.5),
        ]
        if min(np.count_nonzero(g) for g in groups) >= 15:
            yield k, groups


def difference(t, values, groups):
    mid, left, right = [np.mean(values[g], axis=0) for g in groups]
    tc, tl, tr = [np.mean(t[g]) for g in groups]
    out = left + (right - left) * (tc - tl) / (tr - tl)
    return out, out - mid


def offset(out, loss):
    if loss[0] <= 0 or out[0] <= 0:
        raise ValueError("Nonpositive source deficit")
    return loss[1:] / loss[0] - out[1:] / out[0]


def gaia_geometry(h, mask, gaia):
    w = WCS(h)
    projected = []
    for src in [gaia["target"], *gaia["neighbors"]]:
        x, y = map(
            float,
            w.world_to_pixel_values(src["ra_at_epoch_deg"], src["dec_at_epoch_deg"]),
        )
        i, j = round(y), round(x)
        inside = 0 <= i < mask.shape[0] and 0 <= j < mask.shape[1] and mask[i, j]
        projected.append(
            dict(source_id=src["source_id"], xy=[x, y], inside=bool(inside))
        )
    return projected


def run(objects, field):
    digest = next(iter(CONTROL["products"].values()))
    lc = objects / digest
    if sha(lc) != digest:
        raise ValueError("Unexpected light curve")
    meta = validate(lc, TIC, 2)
    gaia = json.loads(field.read_text())
    if (
        gaia["schema"] != "exoseeker.gaia.v1"
        or gaia["tic"] != TIC
        or not gaia["target"]
        or gaia["inputs"][0]["sha256"] != digest
    ):
        raise ValueError("Expected matching Gaia control")
    with fits.open(lc, memmap=False) as h:
        a = h["APERTURE"]
        mask = (a.data & 2) > 0
        if mask.sum() != a.header["NPIXSAP"]:
            raise ValueError("Aperture mask mismatch")
        loc = gaia_geometry(a.header, mask, gaia)
        d = h["LIGHTCURVE"].data
        t = np.asarray(d["TIME"], float)
        f = np.asarray(d["SAP_FLUX"], float)
        xy = np.column_stack(
            [
                d["MOM_CENTR1"] - a.header["CRVAL1P"],
                d["MOM_CENTR2"] - a.header["CRVAL2P"],
            ]
        )
        motion = np.column_stack([d["POS_CORR1"], d["POS_CORR2"]])
        good = (
            (d["QUALITY"] == 0)
            & np.isfinite(t)
            & np.isfinite(f)
            & np.isfinite(xy).all(axis=1)
            & np.isfinite(motion).all(axis=1)
        )
        cadences = d["CADENCENO"].copy()
    frames = None
    if TPF.exists():
        verify_pixels(TPF)
        with fits.open(TPF) as p:
            px = p["PIXELS"].data
            if (
                not np.array_equal(cadences, px["CADENCENO"])
                or not np.allclose(t[good], px["TIME"][good], rtol=0, atol=1e-7)
                or not np.array_equal(mask, (p["APERTURE"].data & 2) > 0)
            ):
                raise ValueError("Products misaligned")
            frames = np.asarray(px["FLUX"], float)
            good &= (px["QUALITY"] == 0) & np.isfinite(frames[:, mask]).all(axis=1)
    estimates = []
    for k, groups in epochs(t, good):
        raw = np.column_stack([f, f[:, None] * xy])
        corrected = np.column_stack([f, f[:, None] * (xy - motion)])
        outside, deficit = difference(t, corrected, groups)
        row = dict(
            cycle=k / 2,
            counts=[int(g.sum()) for g in groups],
            depth=float(deficit[0] / outside[0]),
            raw_offset=offset(*difference(t, raw, groups)).tolist(),
            corrected_offset=offset(outside, deficit).tolist(),
        )
        if frames is not None:
            out, loss = difference(t, frames, groups)
            y, x = np.nonzero(mask)

            def moments(a):
                v = a[mask]
                return np.array([v.sum(), x @ v, y @ v])

            row["pixel_offset"] = offset(moments(out), moments(loss)).tolist()
            row["image_e_per_s"] = np.where(mask, loss, 0).tolist()
        estimates.append(row)
    if not estimates:
        raise ValueError("No supported events")
    return dict(
        schema="exoseeker.pixel_control.v1",
        tic=TIC,
        sector=2,
        completed_utc=datetime.now(UTC).isoformat(),
        code_sha256=sha(Path(__file__)),
        lightcurve_sha256=digest,
        gaia_sha256=sha(field),
        tpf_sha256=sha(TPF) if frames is not None else None,
        reference=REF,
        aperture=mask.astype(int).tolist(),
        gaia_positions=loc,
        crowdsap=meta["CROWDSAP"],
        flfrcsap=meta["FLFRCSAP"],
        events=estimates,
        limitation="Flux moments only. No calibrated PRF model or source attribution.",
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--download", action="store_true")
    cli.add_argument("--objects", type=Path, default=ROOT / "data" / "objects")
    cli.add_argument(
        "--gaia", type=Path, default=ROOT / "results" / "gaia" / f"{TIC}.json"
    )
    args = cli.parse_args()
    if args.download:
        acquire()
    result = run(args.objects, args.gaia)
    folder = ROOT / "results" / "pixels"
    folder.mkdir(parents=True, exist_ok=True)
    payload = encode(result).encode()
    dest = folder / (hashlib.sha256(payload).hexdigest() + ".json")
    with NamedTemporaryFile(dir=folder) as f:
        f.write(payload)
        f.flush()
        os.fsync(f.fileno())
        os.link(f.name, dest)
        sync_dir(folder)
    print(dest)
