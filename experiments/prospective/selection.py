"""Reconstruct the protocol and split from pinned catalog snapshots only."""

import csv
import json
import random
import re
from pathlib import Path

from astropy.coordinates import SkyCoord

from exoseeker.store import sha
from experiments import partitions
from experiments.pilot import fetch
from experiments.pilot import run as pilot

ROOT = fetch.ROOT
FOLDER = ROOT / "results/prospective"
PROTOCOL = ROOT / "config/prospective.json"
SPLITS = ROOT / "config/prospective_splits.json"
PINS = ROOT / "config/prospective_pins.json"
SEED = 20261219
PLANETS = {
    "HAT-P-11 b",
    "WASP-19 b",
    "WASP-43 b",
    "GJ 357 b",
    "WASP-121 b",
    "WASP-100 b",
}


def formatted(obj):
    return (json.dumps(obj, indent=2, allow_nan=False) + "\n").encode()


def select(folder=FOLDER):
    def read_rows(name):
        with (folder / (name + ".csv")).open() as stream:
            return list(csv.DictReader(stream))

    sources = {
        name: dict(
            url=(folder / (name + ".url")).read_text(), sha256=sha(folder / name)
        )
        for name in ["eb.csv", "fp.csv", "ps.csv", "check.csv"]
    }
    if sources["eb.csv"] != fetch.protocol()["catalogs"]["eb.csv"]:
        raise ValueError("Changed TESS-EBs source")
    inventory = json.loads((folder / "caom.json").read_bytes())
    if inventory["status"] != "COMPLETE" or inventory["paging"]["rowsFiltered"] != len(
        inventory["data"]
    ):
        raise ValueError("Incomplete CAOM")
    planets = read_rows("ps") + read_rows("check")
    flagged = read_rows("fp")
    reserved, _, _ = partitions.history()
    cases = []
    for r in read_rows("eb"):
        tic = int(r["tess_id"])
        if (
            r["source"] != "Light Curve File (LCF)"
            or r["signal_id"] != "1"
            or "1" not in r["sectors"].split(",")
            or f"tic:{tic}" in reserved
            or any(h["tic_id"] == f"TIC {tic}" for h in planets)
        ):
            continue
        fp = [
            s
            for s in flagged
            if s["tid"] == str(tic)
            and s["tfopwg_disp"] == "FP"
            and abs(float(r["period"]) / float(s["pl_orbper"]) - 1) < 0.002
        ]
        if not fp:
            continue
        if len(fp) != 1:
            raise ValueError("Ambiguous TOI")
        cases.append(
            dict(
                tic=tic,
                kind="EB",
                name="TOI-" + fp[0]["toi"],
                period_d=float(r["period"]),
                epoch_bjd_tdb=2457000 + float(r["bjd0"]),
                ra=float(r["ra"]),
                dec=float(r["dec"]),
                date=r["date_modified"],
                source="https://doi.org/10.17909/t9-9gm4-fx30",
                toi=fp[0],
            )
        )
    for name in sorted(PLANETS):
        r = max(
            [
                row
                for row in planets
                if row["pl_name"] == name
                and row["pl_tsystemref"] == "BJD-TDB"
                and row["pl_orbper"]
                and row["pl_tranmid"]
            ],
            key=lambda row: (row["rowupdate"], row["pl_refname"]),
        )
        cases.append(
            dict(
                tic=int(r["tic_id"].split()[-1]),
                kind="planet",
                name=name,
                period_d=float(r["pl_orbper"]),
                epoch_bjd_tdb=float(r["pl_tranmid"]),
                ra=float(r["ra"]),
                dec=float(r["dec"]),
                date=r["rowupdate"],
                source=re.search(r"href=(\S+)", r["pl_refname"])[1],
                gaia_dr3=r["gaia_dr3_id"].split()[-1],
            )
        )
    if len(cases) != 12:
        raise ValueError("Unexpected host count")
    coords = SkyCoord([r["ra"] for r in cases], [r["dec"] for r in cases], unit="deg")
    for i in range(1, len(cases)):
        if coords[i].separation(coords[:i]).arcsec.min() < 120:
            raise ValueError("Inspect neighboring apertures")
    for r in cases:
        rows = [
            x
            for x in inventory["data"]
            if int(x["target_name"]) == r["tic"]
            and x["dataRights"] == "PUBLIC"
            and x["provenance_name"] == "SPOC"
            and x["dataURL"].endswith("-s_lc.fits")
            and x["t_exptime"] == 120
        ]
        row = min(rows, key=lambda x: (x["sequence_number"], x["obsid"]))
        name = row["dataURL"].split("/")[-1]
        if not re.fullmatch(r"tess\d+-s\d{4}-\d{16}-\d{4}-s_lc\.fits", name):
            raise ValueError("Unexpected product name")
        r.update(sector=row["sequence_number"], obsid=row["obsid"], product=name)
    return dict(
        schema="exoseeker.prospective.design.v1",
        accessed_utc="2026-12-19",
        question="At least one additional matched binary warning and zero additional matched planet warnings on evaluation hosts",
        selection_seed=SEED,
        per_class_calibration=2,
        endpoint_minutes={"planet": 20, "EB": 60},
        period_relative=0.002,
        min_events=3,
        eb_aliases=[0.5, 1, 2],
        diagnostic=dict(
            min_supported=4,
            min_per_region=8,
            positive_fraction=0.8,
            minimum_contrast=3.0,
            ratio_floor=0.03,
        ),
        max_fits_bytes=30 * 2**20,
        max_per_product=2621440,
        threads=1,
        catalogs=sources,
        caom=dict(
            url="https://mast.stsci.edu/api/v0/invoke",
            query_sha256=sha(folder / "caom-query.json"),
            response_sha256=sha(folder / "caom.json"),
        ),
        pilot_sha256=fetch.FROZEN,
        pilot_runner_sha256=sha(Path(pilot.__file__)),
        lock_sha256=sha(ROOT / "uv.lock"),
        cases=sorted(cases, key=lambda r: r["tic"]),
    )


def split(cfg):
    import hashlib

    rng = random.Random(cfg["selection_seed"])
    plan = dict(
        schema="exoseeker.validation_splits.v1",
        state="frozen",
        seed=cfg["selection_seed"],
        history_sha256=partitions.history()[2],
        protocol_sha256=hashlib.sha256(formatted(cfg)).hexdigest(),
        development=[],
        calibration=[],
        evaluation=[],
    )
    for kind in ("EB", "planet"):
        group = [r for r in cfg["cases"] if r["kind"] == kind]
        picked = rng.sample(group, cfg["per_class_calibration"])
        for r in group:
            cohort = "calibration" if r in picked else "evaluation"
            plan[cohort].append(
                dict(
                    tics=[r["tic"]],
                    aliases=[r["name"]],
                    gaia_dr3=[r["gaia_dr3"]] if "gaia_dr3" in r else [],
                )
            )
    partitions.validate(plan, protocol=formatted(cfg), require_frozen=True)
    return plan
