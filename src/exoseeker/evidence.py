"""Attach independently computed control fits by exact run, curve and source identities."""

import hashlib
import json
import math
import os
import shutil
import tempfile
import time
from datetime import datetime
from pathlib import Path

from .store import sha, sync_dir

# Only the verified Sector 2 DR42 TIC 9054370 control is eligible.
PIXEL_PRODUCT = "tess2018234235059-s0002-0000000009054370-0121-s_tp.fits"
PIXEL_SHA256 = "37314d515617b3e436d72178d04f6e5ef883b80951aaeedf77572adb569f4b0e"
PIXEL_BYTES = 57_038_400


def check_pixel_file(path):
    if (
        path.is_symlink()
        or not path.is_file()
        or path.stat().st_size != PIXEL_BYTES
        or sha(path) != PIXEL_SHA256
    ):
        raise ValueError("Missing or incorrect source pixel file")


def copy_pixel_file(source, dest):
    """Publish a separate inode so named FITS edits cannot alter archived bytes."""
    check_pixel_file(source)
    if dest.is_symlink():
        raise ValueError("Unexpected pixel symlink")
    detach = dest.exists() and source.samefile(dest)
    if dest.exists() and not detach:
        check_pixel_file(dest)
        return
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        staged = Path(tmp) / "verified"
        shutil.copyfile(source, staged)
        with staged.open("rb") as stream:
            os.fsync(stream.fileno())
        check_pixel_file(staged)
        if detach:
            # Upgrade the original hardlinked cache without modifying its contents.
            if not source.samefile(dest):
                raise ValueError("Pixel alias changed during verification")
            os.replace(staged, dest)
        else:
            os.link(staged, dest)  # Atomic publication without clobbering.
    sync_dir(dest.parent)


def agreement(bls, tls):
    """Conservative consistency diagnostic. Aliases never imply equivalence."""
    p = bls["period_d"]
    ratio = tls["period_d"] / p
    if abs(ratio - 1) > 0.002:
        if min(abs(ratio / r - 1) for r in (0.5, 2.0)) <= 0.002:
            return "possible period alias"
        return "periods differ"
    # Compare predicted midpoints across actual sampled windows. A good
    # frequency match alone can still describe an unrelated phase.
    dt = tls["epoch_bjd_tdb"] - 2457000
    width = min(bls["duration_h"], tls["duration_h"]) / 48
    offsets = [
        abs(math.remainder(x["btjd"] - dt, tls["period_d"]))
        for x in bls["sampled_events"]
    ]
    if len(offsets) < 3 or tls["sampled_events"] < 3:
        return "insufficient event coverage"
    if max(offsets) > width:
        return "timing disagreement"
    return "period and timing consistent"


def read_tls(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2**20:
        raise ValueError("Require a small regular TLS result file")
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if path.name != digest + ".json":
        raise ValueError("TLS evidence digest mismatch")
    result = json.loads(raw)
    try:
        if (
            result["schema"] != "exoseeker.tls.v1"
            or result["sample"] != "development control"
        ):
            raise ValueError("Only TLS development controls can be imported")
        prov = result["provenance"]
        if (
            prov["algorithm"] != "Transit Least Squares"
            or not prov["versions"]["transitleastsquares"]
            or not prov["config"]
            or not result["limitations"]
            or not prov["code_sha256"]
            or not prov["lock_sha256"]
        ):
            raise ValueError("Incomplete TLS provenance")
        if datetime.fromisoformat(result["completed_utc"]).tzinfo is None:
            raise ValueError("Expected timezone-aware timestamp")
        s = result["signal"]
        for key in (
            "period_d",
            "epoch_bjd_tdb",
            "duration_h",
            "depth_percent",
            "sde",
            "sampled_events",
        ):
            if type(s[key]) not in (int, float) or not math.isfinite(s[key]):
                raise ValueError("Invalid TLS signal")
        if not (
            0 < s["duration_h"] < s["period_d"] * 24
            and 0 < s["depth_percent"] <= 100
            and s["epoch_bjd_tdb"] > 2457000
            and s["sampled_events"] >= 0
        ):
            raise ValueError("Invalid TLS units or parameters")
    except (TypeError, KeyError) as exc:
        raise ValueError("Invalid TLS control record") from exc
    return result, digest, raw


def ingest_tls(store, path):
    result, digest, raw = read_tls(Path(path))
    return attach_model(store, result, digest, raw, "TLS")


def ingest_fit(store, path):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2**20:
        raise ValueError("Require a small regular transit fit")
    raw = path.read_bytes()
    d = json.loads(raw)
    embedded = d.pop("content_sha256", None)
    if (
        hashlib.sha256(
            json.dumps(d, sort_keys=True, allow_nan=False).encode()
        ).hexdigest()
        != embedded
    ):
        raise ValueError("Physical fit checksum mismatch")
    prov = d["provenance"]
    if (
        d["schema"] != "exoseeker.fit.v1"
        or d["sample"] != "development control"
        or prov["algorithm"] != "BATMAN"
        or not prov["code_sha256"]
        or not prov["lock_sha256"]
        or not d["limitations"]
        or not d["bootstrap"]["accepted"]
    ):
        raise ValueError("Incomplete physical fit")
    plot = d["plot"]
    hours = plot["hours"]
    if (
        len(hours) < 3
        or any(b <= a for a, b in zip(hours, hours[1:]))
        or any(
            len(plot[k]) != len(hours) or not all(math.isfinite(v) for v in plot[k])
            for k in ("hours", "flux", "model", "residual_ppm")
        )
    ):
        raise ValueError("Inconsistent fitted series")
    if not 0 < d["signal"]["radius_ratio"] < 1:
        raise ValueError("Invalid radius ratio")
    return attach_model(store, d, hashlib.sha256(raw).hexdigest(), raw, "BATMAN")


def attach_model(store, result, digest, raw, algorithm):
    key = result["run_id"]
    with store.db() as db:
        run = db.execute(
            """SELECT r.manifest,m.comparison,c.digest,b.digest AS comparison_digest FROM runs r
            JOIN jobs j ON r.id=j.id AND j.state='completed'
            JOIN dependencies a ON a.child=r.id AND a.position=0
            JOIN results m ON m.job=a.parent JOIN jobs b ON b.id=a.parent
            JOIN dependencies d ON d.child=r.id AND d.position=1
            JOIN jobs c ON c.id=d.parent AND c.state='completed' WHERE r.id=?""",
            (key,),
        ).fetchone()
    if not run:
        raise ValueError("Unknown or incomplete run")
    manifest = json.loads(run["manifest"])
    expected = [
        {k: p[k] for k in ("name", "sector", "sha256")} for p in manifest["products"]
    ]
    actual = [{k: p[k] for k in ("name", "sector", "sha256")} for p in result["inputs"]]
    if (
        result["tic"] != manifest["tic"]
        or actual != expected
        or result["sectors"] != [p["sector"] for p in expected]
    ):
        raise ValueError("Model input manifest mismatch")
    if (
        result["provenance"]["curve_sha256"] != run["digest"]
        or sha(store.artifact(run["digest"])) != run["digest"]
    ):
        raise ValueError("Model curve differs from the checkpoint")
    if (
        algorithm == "BATMAN"
        and result["provenance"]["bls_comparison_sha256"] != run["comparison_digest"]
    ):
        raise ValueError("Physical fit used a different BLS solution")
    label = (
        agreement(json.loads(run["comparison"])["signal"], result["signal"])
        if algorithm == "TLS"
        else "conditional transit fit"
    )
    with store.db(True) as db:
        db.execute(
            "INSERT OR IGNORE INTO analysis_evidence VALUES(?,?,?,?)",
            (digest, algorithm, raw, time.time()),
        )
        if db.execute(
            "INSERT OR IGNORE INTO evidence_links VALUES(?,?,?)", (key, digest, label)
        ).rowcount:
            db.execute(
                "INSERT INTO events(time,action,detail) VALUES(?,?,?)",
                (time.time(), algorithm + " attached", digest),
            )
    return dict(run=key, digest=digest, agreement=label)


def ingest_gaia(store, path):
    """Associate a local, TIC-specific Gaia extract with runs containing its exact reference sector."""
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2**20:
        raise ValueError("Require a small regular Gaia result file")
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    d = json.loads(raw)
    if (
        d["schema"] != "exoseeker.gaia.v1"
        or d["sample"] != "development control"
        or d["provenance"]["catalog"] != "Gaia DR3"
        or not d["provenance"]["code_sha256"]
        or not d["provenance"]["sha256"]
        or not d["limitations"]
        or d["radius_arcsec"] != 90
        or len(d["inputs"]) != 1
        or d["inputs"][0]["sector"] != 2
        or len(d["neighbors"]) > 500
    ):
        raise ValueError("Unexpected Gaia input")
    for source in d["neighbors"]:
        if (
            not source["source_id"].isdigit()
            or not 0 <= source["separation_arcsec"] <= 90
        ):
            raise ValueError("Invalid Gaia neighbor")
    with store.db(True) as db:
        links = []
        for key, manifest in db.execute(
            "SELECT r.id,r.manifest FROM runs r JOIN jobs j USING(id) WHERE j.tic=? AND j.state='completed'",
            (d["tic"],),
        ):
            products = json.loads(manifest)["products"]
            if any(
                d["inputs"][0] == {k: p[k] for k in ("name", "sector", "sha256")}
                for p in products
            ):
                links.append(key)
        if not links:
            raise ValueError("No matching control products for Gaia extract")
        db.execute(
            "INSERT OR IGNORE INTO analysis_evidence VALUES(?,'Gaia DR3',?,?)",
            (digest, raw, time.time()),
        )
        for key in links:
            db.execute(
                "INSERT OR IGNORE INTO evidence_links VALUES(?,?,?)",
                (key, digest, "Sector 2 field context"),
            )
    return dict(
        tic=d["tic"], digest=digest, neighbors=len(d["neighbors"]), runs=len(links)
    )


def ingest_pixels(store, path):
    """Bind verified pixel diagnostics to the exact control, field and light curve."""
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 2**20:
        raise ValueError("Require a small regular diagnostic file")
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if path.name != digest + ".json":
        raise ValueError("Pixel diagnostic digest mismatch")
    d = json.loads(raw)
    if (
        d["schema"] != "exoseeker.pixel_control.v1"
        or d["tic"] != 9054370
        or d["sector"] != 2
        or not d["events"]
        or not d["code_sha256"]
        or not d["limitation"]
    ):
        raise ValueError("Only the TIC 9054370 Sector 2 diagnostic is supported")
    if d["tpf_sha256"]:
        if d["tpf_sha256"] != PIXEL_SHA256:
            raise ValueError("Unpinned pixel digest")
        for event in d["events"]:
            image = event["image_e_per_s"]
            if len(image) != len(d["aperture"]) or any(
                len(row) != len(mask) or not all(math.isfinite(x) for x in row)
                for row, mask in zip(image, d["aperture"], strict=True)
            ):
                raise ValueError("Invalid difference image")
    elif any("image_e_per_s" in event for event in d["events"]):
        raise ValueError("Pixel samples require a verified target pixel file")
    with store.db() as db:
        links = []
        for key, manifest, gaia in db.execute(
            """SELECT r.id,r.manifest,a.payload FROM runs r JOIN jobs j USING(id)
            JOIN evidence_links e ON e.run=r.id JOIN analysis_evidence a ON a.digest=e.digest
            WHERE e.digest=? AND a.algorithm='Gaia DR3' AND j.tic=? AND j.state='completed'""",
            (d["gaia_sha256"], d["tic"]),
        ):
            product = json.loads(manifest)
            if (
                len(product["products"]) == 1
                and product["products"][0]["sha256"] == d["lightcurve_sha256"]
                and product["reference"] == d["reference"]
                and hashlib.sha256(gaia).hexdigest() == d["gaia_sha256"]
            ):
                links.append(key)
        if not links:
            raise ValueError(
                "No matching light curve, reference and attached Gaia field"
            )
    if d["tpf_sha256"]:
        copy_pixel_file(
            store.root / "pixels" / PIXEL_PRODUCT, store.artifact(PIXEL_SHA256)
        )
    with store.db(True) as db:
        if d["tpf_sha256"]:
            db.execute(
                "INSERT INTO source_assets VALUES(?,?,?,?) ON CONFLICT(digest) DO NOTHING",
                (PIXEL_SHA256, PIXEL_PRODUCT, PIXEL_BYTES, time.time()),
            )
        db.execute(
            "INSERT OR IGNORE INTO analysis_evidence VALUES(?,'aperture',?,?)",
            (digest, raw, time.time()),
        )
        for key in links:
            db.execute(
                "INSERT OR IGNORE INTO evidence_links VALUES(?,?,?)",
                (key, digest, "aperture diagnostic"),
            )
    return dict(
        tic=d["tic"],
        digest=digest,
        events=len(d["events"]),
        has_pixels=bool(d["tpf_sha256"]),
    )
