"""Post hoc paired sign-control diagnostics. Read a trusted snapshot, never rescore stars."""

import argparse
import json
import math
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

from scipy.stats import binomtest

from exoseeker import calibration_store as cal
from exoseeker.backup import check_snapshot
from exoseeker.store import sha

FINAL = "6801df08a1007b392516ea6137d2edb5e9ed3b8340069116786115b091af8c20"
MARGIN = 0.005
ALPHA = 0.05


def _interval(x, n, level):
    if n == 0:
        return 0.0, 1.0
    bounds = binomtest(x, n).proportion_ci(confidence_level=level, method="exact")
    return float(bounds.low), float(bounds.high)


def compare(pairs, *, family_size=1, margin=MARGIN):
    """Subtraction minus masking. Each input is one pair of decisions on the same draw."""
    if (
        type(family_size) is not int
        or family_size < 1
        or isinstance(margin, bool)
        or not 0 < margin < 1
    ):
        raise ValueError("Invalid family size or equivalence margin")
    counts = Counter()
    for a, b in pairs:
        if type(a) is not bool or type(b) is not bool:
            raise ValueError("Missing or malformed paired outcome")
        counts[a, b] += 1
    n = counts.total()
    if not n:
        raise ValueError("No paired observations")
    added = counts[False, True]
    removed = counts[True, False]
    discordant = added + removed
    level = 1 - ALPHA / (2 * family_size)
    # q = P(disagreement), p = P(subtraction alone | disagreement).
    # Bound the product q(2p-1) over the simultaneous rectangle.
    q = _interval(discordant, n, level)
    p = _interval(added, discordant, level)
    endpoints = [x * (2 * y - 1) for x in q for y in p]
    low, high = min(endpoints), max(endpoints)
    decision = "inconclusive"
    if low > -margin and high < margin:
        decision = "within margin"
    elif high < -margin or low > margin:
        decision = "outside margin"
    return dict(
        n=n,
        neither=counts[False, False],
        both=counts[True, True],
        masked_only=removed,
        subtracted_only=added,
        difference=(added - removed) / n,
        bounds=[low, high],
        margin=margin,
        decision=decision,
    )


def _decision(peak, cutoff):
    snr = peak["depth_snr"]
    if (
        type(snr) not in (int, float)
        or not math.isfinite(snr)
        or type(peak["boxes"]) is not int
        or peak["boxes"] < 0
    ):
        raise ValueError("Invalid trial measurement")
    eligible = peak["boxes"] >= 3
    trigger = eligible and snr > cutoff
    if peak["eligible"] is not eligible or peak["trigger"] is not trigger:
        raise ValueError("Trigger differs from the frozen rule")
    return trigger


def audit(snapshot):
    snapshot = Path(snapshot).resolve(strict=True)
    check_snapshot(snapshot)
    with closing(
        sqlite3.connect((snapshot / "state.sqlite").as_uri() + "?immutable=1", uri=True)
    ) as db:
        row = db.execute(
            "SELECT recipe,payload FROM calibration_files WHERE slot=-1 AND digest=?",
            (FINAL,),
        ).fetchone()
        if not row:
            raise ValueError("Completed development trial is absent")
        recipe, raw = row
        final = json.loads(raw)
        thresholds = final["summary"]["thresholds"]
        groups = {tic: [] for tic in cal.HOSTS}
        for (payload,) in db.execute(
            """SELECT payload FROM calibration_files
            WHERE recipe=? AND slot>=? AND slot<? ORDER BY slot""",
            (recipe, cal.FREEZE, cal.INJECT),
        ):
            data = json.loads(payload)["data"]
            tic = data["case"]["tic"]
            if data["case"]["kind"] != "sign" or data["case"]["draw"] != len(
                groups[tic]
            ):
                raise ValueError("Unexpected evaluation trial")
            groups[tic].append(
                tuple(
                    _decision(data[arm], thresholds[str(tic)][arm]) for arm in cal.ARMS
                )
            )
    hosts = {}
    for tic, pairs in groups.items():
        entry = compare(pairs, family_size=len(groups))
        expected = final["analysis"]["hosts"][str(tic)]["evaluation"]
        if entry["n"] != 1000 or any(
            entry[arm + "_only"] + entry["both"] != expected[arm] for arm in cal.ARMS
        ):
            raise ValueError("Trigger counts differ from the original study")
        hosts[str(tic)] = entry
    return dict(
        schema="exoseeker.paired_trigger_audit.v1",
        scope="Post hoc sign controls on two fixed stars only",
        recipe=recipe,
        final_sha256=FINAL,
        audit_sha256=sha(Path(__file__)),
        family_confidence=1 - ALPHA,
        hosts=hosts,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    try:
        print(
            json.dumps(audit(parser.parse_args().snapshot), indent=2, allow_nan=False)
        )
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
