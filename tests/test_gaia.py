"""Offline geometry and provenance guards. Inputs are synthetic test fixtures."""

import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "gaia_neighbors",
    Path(__file__).resolve().parents[1] / "scripts/gaia_neighbors.py",
)
gaia = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gaia)


def field(*lines):
    return ("\n".join((gaia.COLUMNS, *lines)) + "\n").encode()


def test_motion_and_missing_astrometry():
    result = gaia.inspect_field(
        field(
            "999999999999999999,2016,10,0,0,0,11,1,false",
            "1,2016,10.01,0,1000,0,14,,false",
            "2,2016,10,0.001,,,13,,false",
            "3,2016,10.03,0,,,17,,false",
        ),
        10,
        0,
        2018,
    )
    assert result["target_source_id"] == "999999999999999999"
    near, far = result["neighbors"]
    assert near["separation_arcsec"] == pytest.approx(3.6)
    assert not near["propagated"] and far["propagated"]
    assert far["separation_arcsec"] == pytest.approx(38.0)


def test_ambiguous_target_retained():
    result = gaia.inspect_field(
        field("1,2016,10,0,,,13,,false", "2,2016,10,0.0001,,,13,,true"), 10, 0, 2018
    )
    assert result["target_source_id"] is None
    assert len(result["neighbors"]) == 2
    assert result["candidate_target_ids"] == ["1", "2"]


def test_bad_responses_and_inputs(tmp_path):
    row = "1,2016,10,0,,,13,,false"
    for data in [
        field(),
        field(row, row),
        field(row.replace("10", "NaN")),
        field("1,2016"),
        b"html",
    ]:
        with pytest.raises(ValueError):
            gaia.inspect_field(data, 10, 0, 2018)
    with pytest.raises(ValueError, match="allowlisted"):
        gaia.run(0, tmp_path)
    tic = 100100827
    digest = next(iter(gaia.CONTROLS[str(tic)]["products"].values()))
    (tmp_path / digest).write_text("not a pinned FITS file")
    with pytest.raises(ValueError, match="bytes"):
        gaia.run(tic, tmp_path)


def test_export_never_overwrites(tmp_path):
    target = gaia.save(tmp_path, dict(tic=123, fixture=True))
    with pytest.raises(FileExistsError):
        gaia.save(tmp_path, dict(tic=123, fixture=False))
    assert json.loads(Path(target).read_text())["fixture"] is True
