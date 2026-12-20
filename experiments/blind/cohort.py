"""Rebuild the control selection offline using catalog metadata, never photometry."""

import csv
import hashlib
import json
import random
import re
from collections import Counter
from pathlib import Path

from astropy.coordinates import SkyCoord

from exoseeker.inventory import URI
from exoseeker.store import sha
from experiments.pilot import fetch
from experiments.prospective import selection
from scripts import next_partition

ROOT = fetch.ROOT
FOLDER = ROOT / "results/blind"
PROTOCOL = ROOT / "config/blind.json"
SPLITS = ROOT / "config/blind_splits.json"
METHOD = Path(__file__).with_name("protocol.md")
SEED = 20261220
HISTORY = "6bb0a06cce11ec886ca199823558c4904abcd69ece30e19d869145e6182ab7df"


def select(folder=FOLDER):
    def rows(name):
        with (folder / name).open() as stream:
            return list(csv.DictReader(stream))

    catalogs = {
        name: dict(
            url=(folder / (name + ".url")).read_text(),
            sha256=sha(folder / name),
            accessed_utc="2026-12-19" if name in ("eb.csv", "fp.csv") else "2026-12-20",
        )
        for name in ("eb.csv", "fp.csv", "ps.csv", "ps-check.csv", "mass.csv")
    }
    prior = json.loads(selection.PROTOCOL.read_bytes())
    for name in ("eb.csv", "fp.csv"):
        if catalogs[name]["sha256"] != prior["catalogs"][name]["sha256"]:
            raise ValueError("Changed published label snapshot")
    eb, fp, ps, check, masses = map(rows, catalogs)
    if max(len(fp), len(ps), len(check), len(masses)) >= 3000:
        raise ValueError("Possibly truncated TAP query")
    # The frozen split covers the original and first prospective studies.
    # Later enrollments must not change this selection on replay.
    initial = next_partition.history()[1]
    old = {
        t
        for cohort, tics in initial.items()
        if cohort.split("_")[0]
        in (
            "prospective",
            "controls",
            "pilot",
            "multi",
            "single",
            "instrumental",
            "variable",
        )
        for t in tics
    }
    if len(old) != 33:
        raise ValueError("Unexpected prior cohort")
    ebids = Counter(int(row["tess_id"]) for row in eb)
    pre = {}
    for row in eb:
        t = int(row["tess_id"])
        if (
            t in old
            or ebids[t] != 1
            or row["signal_id"] != "1"
            or not row["period"]
            or row["source"] != "Light Curve File (LCF)"
        ):
            continue
        period = float(row["period"])
        matches = [
            f
            for f in fp
            if f["tid"] == str(t)
            and f["tfopwg_disp"] == "FP"
            and abs(float(f["pl_orbper"]) / period - 1) < 0.002
        ]
        if len(matches) == 1:
            pre[t] = (row, matches[0])

    def tic(row):
        return int(row["tic_id"].removeprefix("TIC "))

    options = sorted({tic(p) for p in ps} - old - set(ebids))
    priorities = random.Random(SEED).sample(options, 32)
    visits = json.loads((folder / "visits.json").read_bytes())
    query = json.loads((folder / "visits-query.json").read_bytes())
    ids = list(map(int, query["params"]["filters"][0]["values"]))
    if (
        ids != sorted(pre) + priorities
        or visits["status"] != "COMPLETE"
        or visits["paging"]["rowsFiltered"] != len(visits["data"])
    ):
        raise ValueError("CAOM targets or page changed")
    binaries = []
    for t, (r, f) in pre.items():
        epoch = 2457000 + float(r["bjd0"])
        period = float(r["period"])
        dt = (float(f["pl_tranmid"]) - epoch + period / 4) % (period / 2) - period / 4
        if abs(dt) * 1440 > 60 or any(tic(c) == t for c in check):
            continue
        binaries.append(
            dict(
                tic=t,
                kind="EB",
                name="TOI-" + f["toi"],
                period_d=period,
                epoch_bjd_tdb=epoch,
                ra=float(r["ra"]),
                dec=float(r["dec"]),
                date=r["date_modified"],
                source="https://doi.org/10.17909/t9-9gm4-fx30",
                toi=f,
                epoch_offset_minutes=dt * 1440,
            )
        )
    planets = []
    for t in priorities:
        names = {p["pl_name"] for p in check if tic(p) == t}
        mass = [
            m
            for m in masses
            if tic(m) == t
            and m["pl_name"] in names
            and m["pl_bmassprov"] == "Mass"
            and m["pl_bmassjlim"] == "0"
            and 0 < float(m["pl_bmassj"]) < 10
        ]
        if len(names) != 1 or len(mass) != 1:
            continue
        r = max(
            (p for p in ps if tic(p) == t and p["pl_name"] in names),
            key=lambda p: (p["rowupdate"], p["pl_refname"]),
        )
        planets.append(
            dict(
                tic=t,
                kind="planet",
                name=r["pl_name"],
                period_d=float(r["pl_orbper"]),
                epoch_bjd_tdb=float(r["pl_tranmid"]),
                ra=float(r["ra"]),
                dec=float(r["dec"]),
                date=r["rowupdate"],
                source=re.search(r"href=(\S+)", r["pl_refname"])[1],
                mass_j=float(mass[0]["pl_bmassj"]),
                mass_source=re.search(r"href=(\S+)", mass[0]["pl_refname"])[1],
                gaia_dr3=r["gaia_dr3_id"].split()[-1],
            )
        )
    for case in planets + binaries:
        choices = []
        for item in visits["data"]:
            if (
                item["target_name"] != str(case["tic"])
                or item["dataRights"] != "PUBLIC"
                or item["provenance_name"] != "SPOC"
                or item["t_exptime"] != 120
                or not 1 <= item["sequence_number"] <= 39
            ):
                continue
            match = URI.fullmatch(item["dataURL"])
            if (
                not match
                or int(match[4]) != case["tic"]
                or int(match[3]) != item["sequence_number"]
            ):
                continue
            if case["kind"] == "EB" and str(item["sequence_number"]) not in pre[
                case["tic"]
            ][0]["sectors"].split(","):
                continue
            choices.append(
                (item["sequence_number"], item["obsid"], item["dataURL"].split("/")[-1])
            )
        if choices:
            sector, obsid, product = min(choices)
            case.update(sector=sector, obsid=obsid, product=product)
    epool = sorted([c for c in binaries if "sector" in c], key=lambda c: c["tic"])
    ppool = [c for c in planets if "sector" in c]
    cases = random.Random(SEED + 1).sample(epool, 12) + ppool[:12]
    if len(cases) != 24:
        raise ValueError("Insufficient hosts")
    coords = SkyCoord([c["ra"] for c in cases], [c["dec"] for c in cases], unit="deg")
    for i in range(1, len(cases)):
        if coords[i].separation(coords[:i]).arcsec.min() < 120:
            raise ValueError("Potentially shared aperture")
    return dict(
        schema="exoseeker.blind.inputs.v1",
        selection_seed=SEED,
        binary_seed=SEED + 1,
        split_seed=SEED + 2,
        per_class_calibration=4,
        eligible={"planet": len(ppool), "EB": len(epool)},
        endpoint_minutes=dict(planet=20, EB=60),
        period_relative=0.002,
        min_events=3,
        eb_aliases=[0.5, 1, 2],
        max_fits_bytes=60 * 2**20,
        max_per_product=2621440,
        threads=1,
        catalogs=catalogs,
        caom=dict(
            url="https://mast.stsci.edu/api/v0/invoke",
            accessed_utc="2026-12-20",
            query=query,
            query_sha256=sha(folder / "visits-query.json"),
            response_sha256=sha(folder / "visits.json"),
        ),
        protocol_sha256=sha(METHOD),
        selection_sha256=sha(Path(__file__)),
        lock_sha256=sha(ROOT / "uv.lock"),
        cases=sorted(cases, key=lambda c: c["tic"]),
    )


def split(cfg):
    plan = dict(
        schema=next_partition.SCHEMA,
        state="frozen",
        history_sha256=HISTORY,
        protocol_sha256=hashlib.sha256(selection.formatted(cfg)).hexdigest(),
        seed=cfg["split_seed"],
        development=[],
        calibration=[],
        evaluation=[],
    )
    rng = random.Random(plan["seed"])
    for kind in ("EB", "planet"):
        group = [c for c in cfg["cases"] if c["kind"] == kind]
        picked = rng.sample(group, cfg["per_class_calibration"])
        for case in group:
            role = "calibration" if case in picked else "evaluation"
            plan[role].append(
                dict(
                    tics=[case["tic"]],
                    aliases=[case["name"]],
                    gaia_dr3=[case["gaia_dr3"]] if "gaia_dr3" in case else [],
                )
            )
    return plan
