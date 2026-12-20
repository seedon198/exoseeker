import math
import os
from itertools import product
from pathlib import Path

import pytest

from exoseeker.backup import backup
from exoseeker.store import Store
from scripts import paired_triggers as audit


def test_equal_totals_are_not_automatically_equivalent():
    # Same 50% rates, maximum or zero disagreement.
    a = audit.compare([(True, False), (False, True)] * 500)
    b = audit.compare([(True, True), (False, False)] * 500)
    assert a["difference"] == b["difference"] == 0
    assert a["decision"] == "inconclusive"
    assert b["decision"] == "within margin"
    assert b["bounds"][1] == pytest.approx(1 - 0.0125 ** (1 / 1000))
    assert (
        audit.compare([(False, False)] * 1000, family_size=2)["decision"]
        == "inconclusive"
    )


def test_symmetry_and_sparse_cells():
    a = audit.compare([(False, True)] * 100)
    b = audit.compare([(True, False)] * 100)
    assert a["decision"] == b["decision"] == "outside margin"
    assert a["difference"] == -b["difference"] == 1
    assert a["bounds"] == pytest.approx([-v for v in reversed(b["bounds"])])
    assert audit.compare([(False, False)])["decision"] == "inconclusive"


def test_small_sample_coverage_by_enumeration():
    # Enumerate counts of both kinds of disagreement and all ties.
    n = 12
    rows = []
    for a in range(n + 1):
        for b in range(n + 1 - a):
            c = n - a - b
            low, high = audit.compare(
                [(False, True)] * a + [(True, False)] * b + [(False, False)] * c
            )["bounds"]
            rows.append((a, b, c, math.comb(n, a) * math.comb(n - a, b), low, high))
    for q, p in product([0.0, 0.01, 0.05, 0.20, 0.5, 0.97, 1.0], repeat=2):
        delta = q * (2 * p - 1)
        coverage = sum(
            w * (q * p) ** a * (q * (1 - p)) ** b * (1 - q) ** c
            for a, b, c, w, low, high in rows
            if low <= delta <= high
        )
        assert 0.95 - 1e-12 <= coverage <= 1 + 1e-12


@pytest.mark.parametrize("bad", [[], [(0, False)], [(True, None)]])
def test_reject_missing_or_invalid(bad):
    with pytest.raises(ValueError):
        audit.compare(bad)


def test_replay_uses_strict_threshold_and_observability():
    trial = dict(boxes=3, eligible=True, depth_snr=11.5, trigger=False)
    assert not audit._decision(trial, 11.5)
    assert not audit._decision(trial | dict(boxes=2, eligible=False), 10)
    with pytest.raises(ValueError, match="frozen"):
        audit._decision(trial, 10)
    with pytest.raises(ValueError, match="measurement"):
        audit._decision(trial | dict(depth_snr=math.nan), 11.5)


def test_no_partial_results(tmp_path):
    snapshot = backup(Store(tmp_path / "store"), tmp_path / "snapshots")
    with pytest.raises(ValueError, match="absent"):
        audit.audit(snapshot)
    (snapshot / "state.sqlite").write_bytes(b"damaged fixture")
    with pytest.raises(ValueError, match="checksum"):
        audit.audit(snapshot)


def test_development_snapshot():
    root = os.environ.get("EXOSEEKER_PAIRED_SNAPSHOT")
    if not root:
        pytest.skip("requires a completed local calibration snapshot")
    records = audit.audit(Path(root))["hosts"]
    assert [
        (v["neither"], v["masked_only"], v["subtracted_only"], v["both"])
        for v in records.values()
    ] == [(895, 36, 63, 6), (908, 33, 49, 10)]
    assert all(v["decision"] == "inconclusive" for v in records.values())
