"""Attach separate TLS control fits by exact run, curve and source identities."""

import hashlib
import json
import math
import time
from datetime import datetime
from pathlib import Path

from .store import sha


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
    key = result["run_id"]
    with store.db() as db:
        run = db.execute(
            """SELECT r.manifest,m.comparison,c.digest FROM runs r
            JOIN jobs j ON r.id=j.id AND j.state='completed'
            JOIN dependencies a ON a.child=r.id AND a.position=0
            JOIN results m ON m.job=a.parent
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
        raise ValueError("TLS input manifest mismatch")
    if (
        result["provenance"]["curve_sha256"] != run["digest"]
        or sha(store.artifact(run["digest"])) != run["digest"]
    ):
        raise ValueError("TLS curve differs from the checkpoint")
    label = agreement(json.loads(run["comparison"])["signal"], result["signal"])
    with store.db(True) as db:
        db.execute(
            "INSERT OR IGNORE INTO analysis_evidence VALUES(?,'TLS',?,?)",
            (digest, raw, time.time()),
        )
        if db.execute(
            "INSERT OR IGNORE INTO evidence_links VALUES(?,?,?)", (key, digest, label)
        ).rowcount:
            db.execute(
                "INSERT INTO events(time,action,detail) VALUES(?,'TLS attached',?)",
                (time.time(), digest),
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
