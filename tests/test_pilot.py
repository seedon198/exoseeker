"""Synthetic unit checks use transient fixtures only. Real replay is opt-in."""

import json
import os
from pathlib import Path

import pytest

from exoseeker.store import encode, identity, sha
from experiments.pilot import fetch
from experiments.pilot.run import measure, run, score, summarize, verify_record, wilson


def test_protocol_excludes_development():
    cfg = fetch.protocol()
    pins = fetch.product_pins()
    assert len(pins) == len(cfg["cases"]) == 12
    assert len({c["tic"] for c in cfg["cases"]}) == 12
    for c in cfg["cases"]:
        assert c["tic"] not in cfg["development_tics"]
        assert f"-s{c['sector']:04d}-{c['tic']:016d}-" in c["product"]
        assert len(pins[c["product"]]) == 64


def test_wilson_support():
    assert wilson(6, 6) == pytest.approx([0.6096657, 1])
    assert wilson(0, 6) == pytest.approx([0, 0.3903343])
    assert wilson(0, 0) is None
    with pytest.raises(ValueError):
        wilson(7, 6)


def evaluate(kind, p, times, flags=()):
    ref = dict(
        tic=10, name="unit", sector=1, kind=kind, period_d=2.0, epoch_bjd_tdb=2457001.0
    )
    signal = dict(
        period_d=p,
        epoch_bjd_tdb=2457001.0,
        duration_h=1,
        depth_percent=1,
        sampled_events=[{"btjd": t} for t in times],
        flags=list(flags),
    )
    return score(ref, signal, fetch.protocol())


def test_alias_guard_and_endpoint_coverage():
    assert evaluate("planet", 2.0, [1, 3, 5])["matched"]
    assert not evaluate("planet", 2.0, [1, 3])["matched"]
    assert not evaluate("planet", 2.003, [1, 3.003, 11.015])["matched"]
    assert not evaluate("planet", 1.0, [1, 2, 3])["matched"]
    alias = evaluate("EB", 1.0, [1, 2, 3])
    assert alias["matched"] and alias["nearest_allowed_ratio"] == 0.5
    assert evaluate("EB", 4.0, [2, 6, 10])["matched"]
    assert not evaluate("EB", 2.0, [1, 3, 5.1])["matched"]


def test_unmatched_binary_never_counts_as_success():
    rows = [
        evaluate("EB", 1.0, [1, 2, 3]),
        evaluate("EB", 2.0, [1, 3, 5], ["deep eclipse"]),
        evaluate("EB", 1.1, [1, 2.1, 3.2], ["deep eclipse"]),
        evaluate("planet", 2.0, [1, 3, 5], ["odd/even mismatch"]),
        evaluate("planet", 1.0, [1, 2, 3]),
    ]
    metrics = summarize(rows)
    assert metrics["planet_recovered"]["n"] == 1
    assert metrics["planet_unflagged"]["n"] == 0
    assert metrics["eb_flagged"]["n"] == 1
    assert metrics["eb_flagged"]["total"] == 3
    assert metrics["eb_unflagged"]["total"] == 2
    assert metrics["eb_unflagged"]["n"] == 1


def test_record_integrity_and_no_overwrite(tmp_path):
    path = tmp_path / "fixture.json"
    data = {"test": "unit", "signal": {}}
    content = encode(data | dict(sha256=identity(data))).encode()
    fetch.publish(path, content)
    assert verify_record(path, {"test": "unit"}) == data
    with pytest.raises(ValueError):
        verify_record(path, {"test": "wrong"})
    with pytest.raises(ValueError):
        fetch.publish(path, b"modified")
    path.write_bytes(content.replace(b"unit", b"bad"))
    with pytest.raises(ValueError):
        verify_record(path, {"test": "bad"})


@pytest.mark.skipif(
    not os.environ.get("EXOSEEKER_PILOT"), reason="requires frozen pilot files"
)
def test_real_pilot_reuse_and_replay(tmp_path):
    folder = Path(os.environ["EXOSEEKER_PILOT"])
    pilot = json.loads((folder / "report.json").read_bytes())
    assert sha(folder / "report.json") == (folder / "report.sha256").read_text().strip()
    # Only write into a private scratch directory.
    for c in pilot["cases"]:
        name = f"result-{c['tic']}.json"
        (tmp_path / name).write_bytes((folder / name).read_bytes())
    assert run(folder, tmp_path) == pilot
    for c in [
        next(c for c in pilot["cases"] if c["kind"] == kind)
        for kind in ["EB", "planet"]
    ]:
        result = json.loads((tmp_path / f"result-{c['tic']}.json").read_bytes())
        assert measure(folder / c["product"]) == result["signal"]
