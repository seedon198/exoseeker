"""No synthetic signal is routed to the control store."""

import csv
import json
import os
from pathlib import Path

import numpy as np
import pytest

from exoseeker.store import encode, identity, sha
from experiments.multi import report, search


def test_unique_named_inputs():
    cfg, pins = search.plan()
    assert cfg["tic"] == 259377017
    assert cfg["tic"] not in cfg["excluded_tics"]
    assert [c["sector"] for c in cfg["products"]] == [3, 4, 5]
    assert len(pins) == 3
    assert all(c["tic"] == cfg["tic"] for c in cfg["products"])
    assert set(c["name"] for c in cfg["labels"]) == {
        "TOI-270 b",
        "TOI-270 c",
        "TOI-270 d",
    }


def test_observed_centers_and_masks_across_gaps():
    t = np.array([0.0, 0.85, 0.98, 1.0, 1.2, 3.0, 3.1, 45.0, 45.2])
    signal = dict(period_d=2.0, epoch_bjd_tdb=2457001.0, duration_h=4.0)
    hits = search.omitted(t, signal, 0.75)
    np.testing.assert_array_equal(
        hits, [False, False, True, True, False, True, True, True, False]
    )
    assert search.encode_ranges(hits) == [[2, 4], [5, 8]]
    assert search.encode_ranges(~hits) == [[0, 2], [4, 5], [8, 9]]
    np.testing.assert_allclose(
        report.phase(t, signal)[hits], [-0.48, 0.0, 0.0, 2.4, 0.0], atol=1e-9
    )


def test_repetition_ambiguity_and_alias_guard():
    cfg, _ = search.plan()
    labels = [dict(name="fixture", period_d=3.0, epoch_bjd_tdb=2457001.0)]

    def evaluate(p, times, seen=(), refs=labels):
        return report.compare(
            dict(period_d=p, sampled_events=[dict(btjd=t) for t in times]),
            refs,
            cfg,
            seen,
        )

    assert evaluate(3.0, [1, 4, 7])["outcome"] == "recovered"
    assert evaluate(3.0, [1, 4, 7], ["fixture"])["outcome"] == "repeated"
    assert evaluate(3.0, [1, 4, 7], refs=labels * 2)["outcome"] == "ambiguous"
    assert evaluate(3.0, [1, 4])["outcome"] == "unmatched"
    assert evaluate(3.005, [1, 4.005, 13.02])["outcome"] == "unmatched"
    for period, ratio in [(1.5, 0.5), (6.0, 2.0)]:
        result = evaluate(period, [1, 1 + period, 1 + 2 * period])
        assert result["outcome"] == "unmatched"
        assert result["comparisons"][0]["possible_alias"] == ratio


def test_cache_integrity_and_parent(tmp_path):
    p = tmp_path / "fixture.json"
    header = {"parent": "first"}
    d = {"header": header, "masked": 99}
    p.write_text(encode(d | dict(sha256=identity(d))))
    assert search.verify_cache(p, header) == d
    with pytest.raises(ValueError):
        search.verify_cache(p, {"parent": "different"})
    p.write_text(p.read_text().replace('"masked":99', '"masked":98'))
    with pytest.raises(ValueError):
        search.verify_cache(p, header)


@pytest.mark.skipif(
    not os.environ.get("EXOSEEKER_MULTI"),
    reason="requires three pilot TOI-270 inputs and report",
)
def test_inputs_and_rebuild_on_scratch_copy(tmp_path, monkeypatch):
    raw = Path(os.environ["EXOSEEKER_MULTI"])
    cfg, _ = search.plan()
    assert sha(raw / "caom.json") == cfg["caom_sha256"]
    inventory = json.loads((raw / "caom.json").read_text())
    assert sha(raw / "ps.csv") == cfg["ps_sha256"]
    with (raw / "ps.csv").open(newline="") as f:
        refs = [
            r for r in csv.DictReader(f) if "2019NatAs...3.1099G" in r["pl_refname"]
        ]
    for label in cfg["labels"]:
        [row] = [r for r in refs if r["pl_name"] == label["name"]]
        assert row["pl_tsystemref"] == "BJD-TDB"
        assert label["period_d"] == float(row["pl_orbper"])
        assert label["epoch_bjd_tdb"] == float(row["pl_tranmid"])
    for product in cfg["products"]:
        [found] = [
            r
            for r in inventory
            if r["dataURL"] == "mast:TESS/product/" + product["product"]
        ]
        assert found["obsid"] == product["obsid"] and found["t_exptime"] == 120
    original = json.loads((raw / "report.json").read_text())
    assert sha(raw / "report.json") == (raw / "report.sha256").read_text().strip()
    assert sha(raw / "folded.png") == original["plot_sha256"]
    assert len(original["passes"]) == 3
    for row in original["passes"]:
        name = f"pass-{row['index']}.json"
        assert sha(raw / name) == row["checkpoint_sha256"]
        (tmp_path / name).write_bytes((raw / name).read_bytes())
    monkeypatch.setattr(
        search, "measure", lambda *args: pytest.fail("Completed pass re-executed")
    )
    assert report.build(raw, tmp_path) == original
    assert sha(tmp_path / "folded.png") == original["plot_sha256"]
