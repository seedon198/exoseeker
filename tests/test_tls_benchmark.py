"""Offline checks of the isolated experiment's interface and scope.

Fixtures exercise only the isolated serializer, without worker writes.
"""

import importlib.util
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

spec = importlib.util.spec_from_file_location(
    "tls_benchmark",
    Path(__file__).resolve().parents[1] / "experiments/tls/benchmark.py",
)
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def test_restrict_control_cases(tmp_path):
    with pytest.raises(ValueError, match="Outside development"):
        bench.load_case(tmp_path, 100100827, [42])
    with pytest.raises(ValueError, match="Missing or damaged"):
        bench.load_case(tmp_path, 100100827, [2])
    with pytest.raises(ValueError, match="Invalid object digest"):
        bench.checked(tmp_path, "../escape")


def test_tls_units_events_and_no_fit():
    result = SimpleNamespace(
        period=2.0,
        T0=1400.125,
        duration=0.1,
        depth=0.987,
        SDE=12.0,
        period_uncertainty=np.inf,
    )
    # A pair of points does not count as a sampled event.
    time = np.array([1400.1, 1400.125, 1400.15, 1402.1, 1402.125, 1404.5])
    signal = bench.summarize(result, time)
    assert signal["duration_h"] == pytest.approx(2.4)
    assert signal["epoch_bjd_tdb"] == 2458400.125
    assert signal["depth_percent"] == pytest.approx(1.3)
    assert signal["sampled_events"] == 1
    assert signal["period_uncertainty_d"] is None
    result.period = np.nan
    with pytest.raises(ValueError, match="No valid TLS peak"):
        bench.summarize(result, time)


def test_reference_rule_keeps_alias_unrecovered():
    reference = dict(
        kind="planet",
        period_d=2.0,
        epoch_bjd_tdb=2458400.5,
        depth_percent=1.0,
        duration_h=2,
    )
    tls = reference | dict(sampled_events=4)
    ok = bench.evaluate(tls, reference, reference)
    assert ok["outcome"] == "known planet control recovered"
    assert ok["bls_period_delta_s"] == 0
    assert ok["bls_epoch_delta_min"] == 0
    alias = bench.evaluate(tls | dict(period_d=1.0), reference, reference)
    assert alias["outcome"] == "planet control missed"
    assert alias["nearest_period_ratio"] == 0.5
    assert alias["novelty"] == "not assessed"


def test_reports_check_integrity_and_provenance(tmp_path):
    case = {"sample": "isolated test fixture"}
    version = {"version": "unit-test"}
    path = bench.publish(tmp_path, case | dict(provenance=version))
    assert path.stem == bench.digest(path)
    assert bench.previous(tmp_path, case, version) == path
    assert bench.previous(tmp_path, case, {"version": "other"}) is None
    with pytest.raises(FileExistsError):
        bench.publish(tmp_path, case | dict(provenance=version))
    path.write_text("corrupt")
    with pytest.raises(ValueError, match="Damaged TLS report"):
        bench.previous(tmp_path, case, version)
