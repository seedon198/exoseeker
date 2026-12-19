"""Artificial association checks and an optional pinned offline replay."""

import json
import os
from pathlib import Path

import numpy as np
import pytest

from exoseeker.store import identity
from experiments.instrumental import run as study


def peak(period=2, centers=(100, 102, 104), flags=()):
    return dict(
        period_d=period,
        sampled_events=[dict(btjd=t, points=3) for t in centers],
        flags=list(flags),
    )


def test_frozen_identity_and_label():
    cfg = study.protocol()
    ref = study.read_config("instrumental_reference.json", study.REFERENCE)
    assert cfg["tic"] == ref["tic"] == 387527558
    assert cfg["sector"] == ref["sector"] == 18
    assert "period_d" not in cfg and "epoch_bjd" not in cfg
    assert (ref["tess_disposition"], ref["tfopwg_disposition"]) == ("IS", "FA")
    pilot = study.fetch.protocol()
    assert cfg["tic"] not in pilot["development_tics"]
    assert all(cfg["tic"] != case["tic"] for case in pilot["cases"])
    assert study.recipe(cfg)["runner_sha256"] == cfg["runner_sha256"]


def test_preserve_unresolved_and_unflagged():
    cfg = study.protocol()
    ref = dict(epoch_bjd=2457100, period_d=2)
    assert study.association(peak(), cfg, ref)["outcome"] == "matched unflagged"
    assert (
        study.association(peak(flags=["deep eclipse"]), cfg, ref)["outcome"]
        == "matched flagged"
    )
    for signal in (
        peak(centers=()),
        peak(centers=(100, 102)),
        peak(centers=(100.02, 102, 104)),
        peak(centers=(100, 102, 104.02)),
        peak(period=2.006),
    ):
        assert study.association(signal, cfg, ref)["outcome"] == "unresolved"


@pytest.mark.parametrize("p,i", [(1, 1), (4, 2)])
def test_alias_never_counts_as_flagging_success(p, i):
    ref = dict(epoch_bjd=2457100, period_d=2)
    result = study.association(
        peak(p, [100, 100 + p, 100 + 2 * p], ["deep eclipse"]), study.protocol(), ref
    )
    assert result["outcome"] == "unresolved" and result["comparisons"][i]["matched"]


def test_window_gap_and_negative_depth():
    ref = dict(epoch_bjd=2457100, period_d=2, duration_h=3)
    windows = study.coverage(
        np.array([99, 100, 104, 105]), np.array([1, 0.99, 1.02, 1]), ref
    )
    assert [r["count"] for r in windows] == [1, 0, 1]
    assert windows[1]["median_depth_percent"] is None
    assert windows[2]["median_depth_percent"] == pytest.approx(-2)


def test_reject_modified_config(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "ROOT", tmp_path)
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "instrumental.json").write_text("{}")
    with pytest.raises(ValueError, match="Altered"):
        study.protocol()


@pytest.mark.skipif(
    not os.environ.get("EXOSEEKER_TEST_DATA"),
    reason="offline instrumental evidence check disabled",
)
def test_pinned_evidence_offline():
    cfg = study.protocol()
    recipe = study.recipe(cfg)
    folder = study.OUT / identity(recipe)
    if not (folder / "score.json").is_file():
        pytest.skip("Frozen instrumental evidence unavailable")
    path = study.product(cfg)
    result = json.loads((folder / f"result-{cfg['tic']}.json").read_bytes())
    score = study.score(cfg, path, folder, recipe)
    data = json.loads(Path(score).read_bytes())
    assert (
        study.association(result["signal"], cfg, data["reference"])["outcome"]
        == data["outcome"]
    )
