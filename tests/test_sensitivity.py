"""Safety bounds and pinned-data regressions for the alternate sample median."""

import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from exoseeker import pipeline, science, sensitivity
from exoseeker.store import encode, sha


def manifest_for(tic, sectors):
    by_sector = {
        int(name.split("-")[1][1:]): dict(
            name=name, sector=int(name.split("-")[1][1:]), sha256=digest
        )
        for name, digest in pipeline.pins(tic).items()
    }
    return dict(
        tic=tic,
        sample="development",
        reference=pipeline.CONTROLS[str(tic)]["reference"],
        products=[by_sector[i] for i in sectors],
    )


@pytest.mark.parametrize("sectors", [(), (2, 2), (3, 2), (2, 29), (2, 3, 29)])
def test_refuse_duplicate_reordered_or_long_span(sectors):
    manifest = manifest_for(100100827, sectors)
    with pytest.raises(ValueError):
        sensitivity.analyze(manifest, [Path("unused")] * len(sectors))


def test_reject_bad_identity_before_opening_observations(tmp_path):
    manifest = manifest_for(9054370, (2,))
    for change in (
        dict(sample="synthetic"),
        dict(tic=100100827),
        dict(reference={}),
        dict(tic=True),
    ):
        with pytest.raises(ValueError):
            sensitivity.analyze(manifest | change, [tmp_path])
    with pytest.raises(ValueError, match="ordered"):
        sensitivity.analyze(manifest, [])
    path = tmp_path / "bad.fits"
    path.write_bytes(b"fixture")
    with pytest.raises(ValueError, match="changed"):
        sensitivity.analyze(manifest, [path])
    manifest["products"][0]["sha256"] = sha(path)
    with pytest.raises(ValueError, match="pinned"):
        sensitivity.analyze(manifest, [path])


def test_output_limit_and_nonfinite_rejection(tmp_path, monkeypatch):
    # Substitute only in this test. Synthetic paths never enter the store.
    manifest = manifest_for(100100827, (2,))
    path = tmp_path / "fixture"
    path.write_bytes(b"fixture")
    monkeypatch.setattr(sensitivity, "sha", lambda _: manifest["products"][0]["sha256"])
    monkeypatch.setattr(science, "validate", lambda *_: None)
    monkeypatch.setattr(science, "raw", lambda *_: ())
    monkeypatch.setattr(science, "detrend", lambda config: {"t": [], "y": [], "e": []})
    monkeypatch.setattr(science, "combine", lambda parts: parts[0])
    monkeypatch.setattr(science, "search", lambda *_: None)
    monkeypatch.setattr(science, "vet", lambda *_: None)
    monkeypatch.setattr(science, "compare", lambda *_: {"test": "x" * 512000})
    with pytest.raises(ValueError, match="size limit"):
        sensitivity.analyze(manifest, [path])
    monkeypatch.setattr(science, "compare", lambda *_: {"test": float("nan")})
    with pytest.raises(ValueError, match="JSON"):
        sensitivity.analyze(manifest, [path])


# Data from one development pass. Two pairs of runs share observations.
DEPTHS = {
    (100100827, (2,)): 1.00821376,
    (100100827, (2, 3)): 1.00578514,
    (100100827, (29,)): 1.00990333,
    (100100827, (29, 30)): 1.00481711,
    (402026209, (2,)): 2.43010967,
    (402026209, (28,)): 2.40163201,
    (9054370, (2,)): 3.00356650,
    (9054370, (29,)): 2.97641256,
    (8989778, (2,)): 16.21139019,
}


@pytest.mark.skipif(
    not os.environ.get("EXOSEEKER_SENSITIVITY_STORE"),
    reason="Needs a closed snapshot with all nine reports",
)
def test_all_nine_completed_control_reports():
    root = Path(os.environ["EXOSEEKER_SENSITIVITY_STORE"])
    wal = root / "state.sqlite-wal"
    assert not wal.exists() or not wal.stat().st_size
    uri = (root / "state.sqlite").resolve().as_uri() + "?mode=ro&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        rows = conn.execute("""SELECT r.manifest,m.comparison FROM runs r
        JOIN jobs j ON r.id=j.id AND j.state='completed'
        JOIN dependencies a ON a.child=r.id AND a.position=0
        JOIN results m ON m.job=a.parent""").fetchall()
    checked = set()
    for raw, base in rows:
        manifest = json.loads(raw)
        key = manifest["tic"], tuple(p["sector"] for p in manifest["products"])
        if key not in DEPTHS:
            continue
        paths = [root / "objects" / p["sha256"] for p in manifest["products"]]
        if len(paths) == 2:
            with pytest.raises(ValueError, match="changed"):
                sensitivity.analyze(manifest, paths[::-1])
        result = sensitivity.analyze(manifest, paths)
        assert manifest == json.loads(raw)
        assert len(encode(result).encode()) <= 512000
        assert result["schema"] == sensitivity.SCHEMA
        assert result["novelty"] == "not assessed"
        assert result["outcome"] == json.loads(base)["outcome"]
        prior = json.loads(base)["signal"]
        assert result["signal"]["depth_percent"] == pytest.approx(DEPTHS[key], abs=1e-7)
        assert result["signal"]["period_d"] == pytest.approx(
            prior["period_d"], abs=1e-9
        )
        assert result["signal"]["flags"] == prior["flags"]
        prov = result["provenance"]
        assert prov["inputs"] == manifest_for(*key)["products"]
        assert prov["preprocessing"] == science.PREP | {"window_d": 1.25}
        assert prov["grid"] == science.GRID and prov["limits"] == science.CHECK
        prov["grid"]["hours"].append(99)
        assert 99 not in science.GRID["hours"]
        assert science.PREP["window_d"] == 0.75
        checked.add(key)
    assert checked == set(DEPTHS)
