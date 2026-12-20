"""The study is a closed set of TESS controls. No test requires a network."""

import os
from collections import Counter
from pathlib import Path

import pytest

from exoseeker.store import sha
from experiments.blind import cohort, evaluate, inputs
from experiments.pilot import fetch
from experiments.prospective.selection import formatted
from scripts import next_partition


def test_frozen_split_before_and_after_history(monkeypatch):
    opened = next_partition.OPENED
    if ("blind", inputs.SPLIT_HASH) in opened:
        opened = opened[: opened.index(("blind", inputs.SPLIT_HASH))]
    monkeypatch.setattr(next_partition, "OPENED", opened)
    cfg, plan = inputs.design()
    assert cohort.split(cfg) == plan
    assert formatted(plan) == cohort.SPLITS.read_bytes()
    assert not plan["development"]
    previous = next_partition.history()[0]
    cases = cfg["cases"]
    assert len({r["tic"] for r in cases}) == len({r["product"] for r in cases}) == 24
    assert not any(f"tic:{r['tic']}" in previous for r in cases)
    assert cfg["max_per_product"] * len(cases) == cfg["max_fits_bytes"] == 60 * 2**20
    for role, n in [("calibration", 4), ("evaluation", 8)]:
        assert Counter(r["kind"] for r in inputs.cohort(role)) == {"planet": n, "EB": n}
    monkeypatch.setattr(
        next_partition, "OPENED", opened + (("blind", inputs.SPLIT_HASH),)
    )
    assert inputs.design() == (cfg, plan)
    with pytest.raises(ValueError, match="Stale partition history"):
        next_partition.validate(plan, protocol=formatted(cfg), require_frozen=True)


def test_catalog_match_contract():
    for case in inputs.design()[0]["cases"]:
        assert 0.5 <= case["period_d"] <= 8
        assert 1 <= case["sector"] <= 39
        assert Path(case["product"]).name == case["product"]
        if case["kind"] == "EB":
            assert case["toi"]["tfopwg_disp"] == "FP"
            assert abs(case["epoch_offset_minutes"]) <= 60
            assert abs(float(case["toi"]["pl_orbper"]) / case["period_d"] - 1) < 0.002
        else:
            assert 0 < case["mass_j"] < 10
            assert case["gaia_dr3"].isdecimal()


def test_drift_or_unknown_role_blocked(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="partition"):
        inputs.cohort("discovery")
    for filename in ("PROTOCOL", "SPLITS"):
        path = tmp_path / filename
        path.write_bytes(getattr(cohort, filename).read_bytes() + b" ")
        with monkeypatch.context() as patch:
            patch.setattr(cohort, filename, path)
            with pytest.raises(ValueError, match="Changed manifest"):
                inputs.design()


def test_refuse_early_access_and_partial_pins(tmp_path, monkeypatch):
    monkeypatch.setattr(
        inputs, "transfer", lambda *args: pytest.fail("premature access")
    )
    monkeypatch.setattr(evaluate, "CUTOFF", tmp_path / "absent.json")
    with pytest.raises(ValueError, match="cutoff"):
        inputs.acquire("evaluation", tmp_path, freeze=True)
    missing = tmp_path / "missing.json"
    monkeypatch.setattr(inputs, "CAL_PINS", missing)
    with pytest.raises(ValueError, match="Missing original"):
        inputs.acquire("calibration", tmp_path)
    missing.write_bytes(b"{}")
    with pytest.raises(ValueError, match="invalid product pins"):
        inputs.acquire("calibration", tmp_path, freeze=True)


def test_disk_reserve_before_transfer(tmp_path, monkeypatch):
    monkeypatch.setattr(inputs, "transfer", lambda *args: pytest.fail("disk low"))
    monkeypatch.setattr(
        inputs.shutil, "disk_usage", lambda _: type("Usage", (), {"free": 2**30})
    )
    with pytest.raises(OSError, match="Low disk"):
        inputs.acquire("calibration", tmp_path)


def test_reconstruct_catalogs_and_check_inputs():
    if not os.getenv("EXOSEEKER_BLIND"):
        pytest.skip("Requires original blind study catalogs and products")
    folder = Path(os.environ["EXOSEEKER_BLIND"])
    assert formatted(cohort.select(folder)) == cohort.PROTOCOL.read_bytes()
    for role, path in [("calibration", inputs.CAL_PINS), ("evaluation", inputs.PINS)]:
        pins = inputs.partitions.load(path)
        for row in inputs.cohort(role):
            name = row["product"]
            assert fetch.check(folder / name, row, pins[name]) == sha(folder / name)


def test_missing_cache_symlink_blocks_access(tmp_path, monkeypatch):
    monkeypatch.setattr(inputs, "transfer", lambda *args: pytest.fail("symlink"))
    case = inputs.cohort("calibration")[0]
    (tmp_path / case["product"]).symlink_to(tmp_path / "elsewhere")
    with pytest.raises(ValueError, match="Unsafe FITS"):
        inputs.acquire("calibration", tmp_path)


def test_held_out_requires_bound_cutoff(tmp_path, monkeypatch):
    monkeypatch.setattr(
        inputs, "transfer", lambda *args: pytest.fail("premature access")
    )
    monkeypatch.setattr(
        evaluate, "run", lambda *args, **kwargs: dict(cohort="calibration", cases=[])
    )
    monkeypatch.setattr(evaluate, "CUTOFF", tmp_path / "changed.json")
    evaluate.CUTOFF.write_text("{}")
    with pytest.raises(ValueError, match="disagrees"):
        inputs.acquire("evaluation", tmp_path)


def test_existing_calibration_is_reverified_and_reused(monkeypatch):
    if not os.getenv("EXOSEEKER_BLIND"):
        pytest.skip("Requires existing calibration products")
    monkeypatch.setattr(
        inputs.requests.Session, "get", lambda *a, **kw: pytest.fail("cache miss")
    )
    folder = Path(os.environ["EXOSEEKER_BLIND"])
    assert inputs.acquire("calibration", folder) == inputs.partitions.load(
        inputs.CAL_PINS
    )
