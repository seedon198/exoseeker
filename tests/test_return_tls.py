"""Read-only checks for the return-visit TLS records. No TLS reruns or downloads."""

import os
from pathlib import Path

import pytest

from exoseeker import evidence
from experiments.tls import returns as study


def test_visit_scope_and_frozen_pins(tmp_path):
    assert set(study.VISITS) == {
        (100100827, (29,)),
        (100100827, (29, 30)),
        (402026209, (28,)),
        (9054370, (29,)),
    }
    assert all(study.tls.digest(p) == h for p, h in study.PINS.items())
    with pytest.raises(ValueError, match="Outside"):
        study.load_case(tmp_path, 100100827, (30,))
    (tmp_path / "state.sqlite-wal").touch()
    with pytest.raises(ValueError, match="quiescent"):
        study.load_case(tmp_path, 100100827, (29,))


def test_reject_missing_or_altered_products(tmp_path, monkeypatch):
    visit = (402026209, (28,))
    with pytest.raises(ValueError, match="Missing or damaged"):
        study.load_case(tmp_path, *visit)
    monkeypatch.setitem(study.PINS, study.tls.MANIFEST, "a" * 64)
    with pytest.raises(ValueError, match="Changed TLS"):
        study.load_case(tmp_path, *visit)


def test_metadata_thread_guard(monkeypatch):
    # Control flow only. This never runs the search or creates a record.
    monkeypatch.setattr(study, "version", lambda name: "2.3.0")
    for k in study.THREADS:
        monkeypatch.setenv(k, "1")
    monkeypatch.setenv("NUMBA_NUM_THREADS", "2")
    with pytest.raises(RuntimeError, match="one-thread"):
        study.metadata(100100827, (29,))


@pytest.mark.skipif(
    not (os.getenv("EXOSEEKER_RETURN_STORE") and os.getenv("EXOSEEKER_RETURN_TLS")),
    reason="supply the inactive return store and TLS outputs",
)
def test_real_control_files_and_scoring():
    root = Path(os.environ["EXOSEEKER_RETURN_STORE"])
    folder = Path(os.environ["EXOSEEKER_RETURN_TLS"])
    found = set()
    for p in folder.glob("*.json"):
        record, _, _ = evidence.read_tls(p)
        visit = (record["tic"], tuple(record["sectors"]))
        assert visit in study.VISITS and visit not in found
        found.add(visit)
        case, curve, bls = study.load_case(root, *visit)
        assert all(record[k] == v for k, v in case.items())
        assert record["signal"]["points"] == len(curve[0])
        meta = record["provenance"]
        assert meta["code_sha256"] == study.tls.digest(Path(study.__file__))
        assert meta["config"] == study.tls.OPTIONS
        assert meta["curve_sha256"] == study.VISITS[visit][1]
        assert meta["bls_comparison_sha256"] == study.VISITS[visit][2]
        assert study.tls.previous(folder, case, meta) == p
        comparison = study.tls.evaluate(record["signal"], case["reference"], bls)
        assert record["comparison"] == comparison
        assert (
            evidence.agreement(bls, record["signal"]) == "period and timing consistent"
        )
        if visit[0] == 9054370:
            assert comparison["nearest_period_ratio"] == 0.5
            assert comparison["outcome"] == "exclude catalogued EB control"
        else:
            assert comparison["outcome"] == "known planet control recovered"
    assert found == study.VISITS.keys()
