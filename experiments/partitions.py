"""Offline validation of proposed TESS host partitions against inspected systems."""

import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARTS = ("development", "calibration", "evaluation")
PINS = {
    "src/exoseeker/controls.json": "8610d25ea605081195e1b5038ae679fa50f21605950dbdab8c1d3b80692d5682",
    "config/pilot.json": "19e59213b8b438d804ca07954041836706f25c684914ee5148164a5b8a951884",
    "config/multi.json": "30db7d1c8598587da7951aba5c67bd6dba1ae11566b21e7b0f46cd01136a387c",
    "config/single.json": "f61dfe4fcd2beca2d8d707e167385691638ae5076a28cd6188d5e120ed174479",
    "config/single_reference.json": "2126b3a5f63a81093003c2ec31cee1c63db3bae2734988dfa110514161c46591",
    "config/paired_trials.json": "676b69c4480183fc3d68d76dd164d5523ce0be155668ecd82d64563329166cfa",
    "experiments/calibration/design.json": "c41b80bfbf23c1e6585e85972f96bc4bdf3ffb23f438216f01173bd38ad93623",
    "config/variable.json": "b9f27dbbe5398a0b3ad2c1673d39e15542adae5515eb9ba60ed8c4b124e88930",
    "config/instrumental.json": "c896f97cc86af09916d7824d09a5492aa35ca30912ab95e5144e75dacda74c7a",
    "config/instrumental_reference.json": "86b751afbd54acfa8a6711d9446afca30b74a60e7b8be16515691665884cdd6c",
}

# Conservative exclusions, including provisional associations. See docs/partitions.md.
EXTRA = {
    100100827: ("4955371367334610048", "TOI-185.01"),
    402026209: ("6535499658122055552", "TOI-232.01"),
    9054370: ("2435808861325313792",),
    8989778: ("2438737101308168576",),
    9727392: (None, "TOI-236.01"),
    259377017: ("4781196115469953024",),
    25155310: ("4666498154837086208", "WASP-126", "TOI-114.01"),
}


def unique_fields(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("Duplicate JSON field")
    return obj


def load(path, digest=None):
    raw = path.read_bytes()
    if digest and hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Changed manifest {path.name}")
    return json.loads(raw, object_pairs_hook=unique_fields)


def alias(value):
    if not isinstance(value, str):
        raise ValueError("Expected a host name")
    name = unicodedata.normalize("NFKC", value).casefold().strip()
    name = re.sub(r"\s+signal\s+[0-9]+$|(?<=\d)\s*[b-z]$", "", name)
    name = re.sub(r"[^a-z0-9.]", "", name)
    if match := re.fullmatch(r"toi(\d+)(?:\.\d+)?", name):
        name = f"toi{int(match[1])}"
    if not re.search(r"[a-z]", name) or name.startswith(("gaia", "tic")):
        raise ValueError(
            "Use typed fields for TIC and Gaia IDs and nonempty host aliases"
        )
    return "alias:" + name


def identifiers(group):
    if not isinstance(group, dict) or set(group) != {"tics", "gaia_dr3", "aliases"}:
        raise ValueError("Each host group needs tics, gaia_dr3 and aliases")
    if not all(isinstance(v, list) for v in group.values()) or not group["tics"]:
        raise ValueError("Expected lists including at least one TIC")
    for tic in group["tics"]:
        if type(tic) is not int or not 0 < tic < 10**16:
            raise ValueError("Expected positive integer TIC")
        yield f"tic:{tic}"
    for source in group["gaia_dr3"]:
        if not isinstance(source, str) or not re.fullmatch(r"[1-9][0-9]{0,18}", source):
            raise ValueError("Expected Gaia DR3 ID as decimal string")
        yield "dr3:" + source
    yield from map(alias, group["aliases"])


def history(root=ROOT):
    inputs = {k: load(root / k, v) for k, v in PINS.items()}
    owners, by_source = {}, {}

    def reserve(source, tic, *names, gaia=None):
        if tic in owners:
            raise ValueError(f"Repeated historical TIC {tic}")
        dr3, *other = EXTRA.get(tic, (None,))
        if gaia:
            dr3 = gaia.removeprefix("Gaia DR3 ")
        names = [n for n in names if n and not n.startswith("TIC ")]
        keys = identifiers(
            dict(tics=[tic], gaia_dr3=[dr3] if dr3 else [], aliases=names + other)
        )
        owners[tic] = sorted(set(keys))
        by_source.setdefault(source, []).append(tic)

    for tic, info in inputs["src/exoseeker/controls.json"].items():
        reserve("controls", int(tic), info["reference"]["name"])
    for f in ("config/paired_trials.json", "experiments/calibration/design.json"):
        if not set(inputs[f]["hosts"]) <= owners.keys():
            raise ValueError("Unexpected calibration hosts")
    for row in inputs["config/pilot.json"]["cases"]:
        reserve("pilot", row["tic"], row["name"], gaia=row.get("gaia"))
    multi = inputs["config/multi.json"]
    reserve("multi", multi["tic"], *(row["name"] for row in multi["labels"]))
    single = inputs["config/single_reference.json"]
    if single["tic"] != inputs["config/single.json"]["tic"]:
        raise ValueError("Single-event reference mismatch")
    reserve("single", single["tic"], single["target"])
    reserve("pilot_catalog_exclusion", 25155310)

    if (
        inputs["config/instrumental_reference.json"]["tic"]
        != inputs["config/instrumental.json"]["tic"]
    ):
        raise ValueError("Instrumental reference mismatch")
    for study in ("instrumental", "variable"):
        row = inputs[f"config/{study}.json"]
        reserve(study, row["tic"], row.get("name"))
    keys = {
        key: f"reserved TIC {tic}" for tic, group in owners.items() for key in group
    }
    # Additional Gaia sources projected inside the TIC 9054370 aperture.
    for source in (
        "2435808861325313920",
        "2435808655166770432",
        "2435808891389719296",
        "2435807379561289728",
    ):
        keys["dr3:" + source] = "possible blend near TIC 9054370"
    raw = json.dumps([PINS, keys], sort_keys=True).encode()
    return keys, by_source, hashlib.sha256(raw).hexdigest()


def validate(plan, *, protocol=None, require_frozen=False, root=ROOT):
    fields = {"schema", "state", "seed", "history_sha256", "protocol_sha256", *PARTS}
    if (
        not isinstance(plan, dict)
        or set(plan) != fields
        or plan["schema"] != "exoseeker.validation_splits.v1"
    ):
        raise ValueError("Invalid partition schema")
    seen, reserved, digest = history(root)
    counts = {}
    tic_only = 0
    for role in PARTS:
        if not isinstance(plan[role], list):
            raise ValueError("Expected lists of host groups")
        counts[role] = len(plan[role])
        for i, group in enumerate(plan[role]):
            for key in identifiers(group):
                if key in seen:
                    raise ValueError(f"{role}[{i}] overlaps {seen[key]} via {key}")
                seen[key] = f"{role}[{i}]"
            if not group["aliases"] and not group["gaia_dr3"]:
                tic_only += 1
    frozen = plan["state"] == "frozen"
    if plan["state"] not in ("draft", "frozen") or require_frozen and not frozen:
        raise ValueError("Expected frozen partitions")
    if plan["history_sha256"] != digest and (
        frozen or plan["history_sha256"] is not None
    ):
        raise ValueError("Inspected host history changed")
    if frozen:
        if not (counts["calibration"] and counts["evaluation"]):
            raise ValueError("Both independent cohorts must be nonempty")
        if type(plan["seed"]) is not int or plan["seed"] < 0:
            raise ValueError("Expected nonnegative integer seed")
        if (
            not protocol
            or hashlib.sha256(protocol).hexdigest() != plan["protocol_sha256"]
        ):
            raise ValueError("Protocol absent or changed")
    return dict(
        state=plan["state"],
        history_sha256=digest,
        reserved=reserved,
        groups=counts,
        tic_only_groups=tic_only,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "plan", nargs="?", type=Path, default=ROOT / "config/validation_splits.json"
    )
    p.add_argument("--require-frozen", action="store_true")
    p.add_argument("--protocol", type=Path)
    args = p.parse_args()
    try:
        result = validate(
            load(args.plan),
            protocol=args.protocol and args.protocol.read_bytes(),
            require_frozen=args.require_frozen,
        )
    except (KeyError, TypeError, OSError, ValueError) as exc:
        p.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
