"""Later-visit fit checks. Only a disposable clone receives attachments."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from exoseeker import evidence
from exoseeker.store import Store, sha
from experiments import returns_fit as visit


def test_frozen_inputs_and_host_allowlist(tmp_path):
    for path, digest in visit.PINS.items():
        assert sha(path) == digest
    assert len({visit.filename(*k) for k in visit.CASES}) == 3
    with pytest.raises(KeyError):
        visit.load(tmp_path, 9054370, (29,))
    with pytest.raises(ValueError, match="separate"):
        visit.run(tmp_path, tmp_path / "out")


def test_refuse_outstanding_wal(tmp_path):
    (tmp_path / "state.sqlite").write_bytes(b"fixture")
    (tmp_path / "state.sqlite-wal").write_bytes(b"uncheckpointed")
    with pytest.raises(ValueError, match="snapshot"):
        visit.snapshot(tmp_path)


def test_damaged_cache_preserved(tmp_path, monkeypatch):
    inputs = tmp_path / "inputs"
    report = tmp_path / visit.filename(*next(iter(visit.CASES)))
    report.write_bytes(b'{"content_sha256":"wrong"}')
    monkeypatch.setattr(visit, "load", lambda *_: ({}, None, None))
    with pytest.raises(ValueError, match="cached fit"):
        visit.run(inputs, tmp_path)
    assert report.read_bytes() == b'{"content_sha256":"wrong"}'


@pytest.mark.skipif(
    not os.getenv("EXOSEEKER_RETURN_FIT_STORE"),
    reason="Needs closed later-visit store and original fit reports",
)
def test_offline_fit_reuse_and_attachments(tmp_path):
    root = Path(os.environ["EXOSEEKER_RETURN_FIT_STORE"])
    paths = []
    for key in visit.CASES:
        path = visit.OUTPUT / visit.filename(*key)
        result = json.loads(path.read_bytes())
        paths.append(path)
        case, curve, signal = visit.load(root, *key)
        assert all(result[k] == v for k, v in case.items())
        assert result.pop("content_sha256") == visit.model.content_digest(result)
        assert (
            result["bootstrap"]["accepted"] == len(result["bootstrap"]["draws"]) == 256
        )
        _, windows = visit.model.events(curve, signal)
        assert result["signal"]["points"] == len(windows[0])
        assert result["signal"]["sampled_events"] == len(set(windows[3]))
        if key == (402026209, (28,)):
            replay = visit.model.fit(case, curve, signal)
            for section in ("bootstrap", "plot", "signal"):
                assert replay[section] == result[section]

    clone = tmp_path / "store"
    shutil.copytree(root, clone)
    db = Store(clone)
    assert not db.verify()
    cmd = [
        sys.executable,
        "-m",
        "exoseeker.cli",
        "--root",
        str(clone),
        "attach-fit",
        *map(str, paths),
    ]
    for _ in range(2):
        rows = [
            json.loads(line)
            for line in subprocess.check_output(cmd, text=True).splitlines()
        ]
        assert [r["run"] for r in rows] == [case[0] for case in visit.CASES.values()]
        assert [r["digest"] for r in rows] == [sha(p) for p in paths]
        with db.db() as conn:
            for item in rows:
                assert (
                    conn.execute(
                        "SELECT count(*) FROM evidence_links WHERE run=? AND digest=?",
                        (item["run"], item["digest"]),
                    ).fetchone()[0]
                    == 1
                )
    # Even a recomputed wrapper checksum cannot authorize another BLS solution.
    result["provenance"]["bls_comparison_sha256"] = "0" * 64
    result["content_sha256"] = visit.model.content_digest(result)
    altered = tmp_path / "altered.json"
    altered.write_text(json.dumps(result))
    with pytest.raises(ValueError, match="different BLS"):
        evidence.ingest_fit(db, altered)
    assert not db.verify()
