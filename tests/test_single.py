"""Offline checks of an isolated single-transit experiment using temporary fixtures."""

import json
import os
from pathlib import Path

import numpy as np
import pytest

with pytest.MonkeyPatch.context() as imports:
    imports.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from experiments.single import acquire, files, score, search


def fixture_curve():
    t = 1 + search.STEP * 0.03 + np.arange(7 * 720) / 720
    x = t - 4
    y = 1000 + 3 * x - 10 * (abs(x) < 4 / 24)
    e = np.ones_like(x) * 2
    return t, y, e


def test_linear_contrast_and_score():
    t, y, e = fixture_curve()
    m = search.contrast(t, y, e, np.array([4.0]), 8)
    assert m["counts"][:, 0].tolist() == [120, 240, 120]
    assert m["supported"][0]
    interior = abs(t - 4) < 4 / 24
    assert m["depth"][0] == pytest.approx(10 / (1000 + 3 * (t[interior].mean() - 4)))
    assert m["score"][0] == pytest.approx(10 / np.sqrt(2 * 4 / 240))


def test_gap_is_unsupported_and_no_fabricated_samples():
    t, y, e = fixture_curve()
    keep = abs(t - 4) > 2 / 24
    m = search.contrast(t[keep], y[keep], e[keep], np.array([4.0]), 8)
    assert not m["supported"][0]
    assert sum(m["counts"][:, 0]) < 480
    assert not search.scan((t, 1000 + 3 * t, e), True)["peaks"]


def test_detection_without_ephemeris():
    r = search.scan(fixture_curve(), True)
    top = r["peaks"][0]
    assert top["duration_h"] == 8 and abs(top["btjd"] - 4) < search.STEP
    assert r["block_omission"]["min_percent"] > 0.9
    assert "period" not in top
    assert r["recurrence"]["counts"]["untested"] > 0


def test_tie_and_overlap():
    peaks = [
        dict(index=i, duration_h=w, score=10)
        for i, w in [(2, 8), (10, 5), (2, 3), (20, 3)]
    ]
    assert search.select(peaks) == peaks[2:]


def test_period_grid_mixed_fail_and_untested():
    t = np.arange(1000) * search.STEP
    m = dict(
        score=np.zeros_like(t),
        depth=np.ones_like(t),
        supported=np.ones_like(t, dtype=bool),
    )
    i = 100
    event = dict(index=i, duration_h=5, depth_percent=1)
    m["score"][i + 288] = 20
    m["depth"][i + 288] = 0.01
    m["supported"][i + 864] = False
    result = search.recurrence(event, t, m)
    assert result["spans"][0]["kind"] == "mixed"
    assert result["spans"][-1]["kind"] == "untested"
    assert result["counts"]["all_failed"] > 0
    assert sum(result["counts"].values()) == 38 * 144 + 1


def test_external_reference_preserves_rank_one_failure():
    peaks = [dict(btjd=11, duration_h=6), dict(btjd=10, duration_h=7)]
    checks = score.assess(
        peaks,
        dict(
            midpoint_bjd_tdb=2457010,
            duration_h=6,
            test_timing_h=1,
            test_duration_fraction=0.2,
        ),
    )
    assert not checks["primary_success"] and checks["matching_ranks"] == [2]
    assert score.assess([], {})["matching_ranks"] == []


def test_bad_content_rejected(tmp_path):
    with pytest.raises(ValueError):
        acquire.verify(b"unit fixture")
    p = tmp_path / "fixture.json"
    files.save(p, dict(fixture=1))
    files.save(p, dict(fixture=1))
    with pytest.raises(ValueError):
        files.save(p, dict(fixture=2))
    p.write_text(json.dumps(dict(fixture=3)))
    with pytest.raises(ValueError):
        files.load(p)


@pytest.mark.skipif(
    not os.environ.get("EXOSEEKER_TEST_DATA"),
    reason="offline single-event control disabled",
)
def test_real_sector_replay():
    path = files.OUTPUT / files.CFG["product"]
    result = files.OUTPUT / f"blind-{files.identity(search.recipe())}.json"
    if not path.exists() or not result.exists():
        pytest.skip("Single-event product or current report unavailable")
    assert acquire.verify(files.read(path, limit=files.CFG["bytes"])) == files.PRODUCT
    stored = files.load(result)
    for arm in ["primary", "sensitivity"]:
        curve = search.science.raw(path, dict(flux=files.CFG[arm], quality=0))
        assert search.scan(curve[:3], arm == "primary") == stored[arm]
