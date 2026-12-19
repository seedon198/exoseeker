"""Score the already-persisted blind result. No access to the flux arrays."""

import json
from pathlib import Path

from exoseeker.store import identity, sha

from .files import CFG, OUTPUT, ROOT, init, load, read, save

REFERENCE = "2126b3a5f63a81093003c2ec31cee1c63db3bae2734988dfa110514161c46591"


def assess(peaks, ref):
    offsets = []
    matches = []
    for i, event in enumerate(peaks, 1):
        dt = (event["btjd"] + 2457000 - ref["midpoint_bjd_tdb"]) * 24
        dw = event["duration_h"] / ref["duration_h"] - 1
        offsets.append(dict(rank=i, center_error_h=dt, width_error_fraction=dw))
        if abs(dt) <= ref["test_timing_h"] and abs(dw) <= ref["test_duration_fraction"]:
            matches.append(i)
    return dict(primary_success=1 in matches, matching_ranks=matches, offsets=offsets)


def evaluate():
    from .search import recipe

    init()
    config = recipe()
    path = OUTPUT / f"blind-{identity(config)}.json"
    result = load(path)
    if result["recipe"] != config or result["label"] != CFG["label"]:
        raise ValueError("Expected frozen blind result")
    ref = json.loads(read(ROOT / "config/single_reference.json", REFERENCE))
    if (ref["tic"], ref["sector"]) != (
        result["metadata"]["TICID"],
        result["metadata"]["SECTOR"],
    ):
        raise ValueError("Wrong host or sector")
    provenance = dict(blind=sha(path), reference=REFERENCE, code=sha(Path(__file__)))
    out = OUTPUT / f"score-{identity(provenance)}.json"
    if not out.exists():
        arms = {
            arm: assess(result[arm]["peaks"], ref) for arm in ("primary", "sensitivity")
        }
        save(
            out,
            dict(recipe=provenance, label=CFG["label"], target=ref["target"], **arms),
        )
    if load(out)["recipe"] != provenance:
        raise ValueError("Scoring identity mismatch")
    return out


if __name__ == "__main__":
    print(evaluate())
