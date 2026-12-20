from pathlib import Path

import pytest

with pytest.MonkeyPatch.context() as imports:
    imports.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from scripts import recovery_kit as kit


def test_numbered_duplicates_require_matching_original():
    assert kit.source_aliases({"export 2.py": "a", "export.py": "a"}) == {
        "export 2.py": "export.py"
    }
    for file in [
        "export 2.py",
        "export 3.py",
        "../export.py",
        "export.pyc",
        "other 2.py",
    ]:
        with pytest.raises(ValueError):
            kit.source_aliases({"export.py": "a", file: "b"})


def test_inventory_rejects_links_and_budget(tmp_path, monkeypatch):
    f = tmp_path / "test"
    f.write_bytes(b"fixture")
    d = tmp_path / "nested"
    d.mkdir()
    (d / "copy").symlink_to(f)
    with pytest.raises(ValueError, match="symlink"):
        kit.inventory(tmp_path)
    (d / "copy").unlink()
    monkeypatch.setattr(kit, "LIMIT", 1)
    with pytest.raises(ValueError, match="budget"):
        kit.inventory(tmp_path)


def test_new_supplements_are_optional_and_pinned(monkeypatch):
    import hashlib
    import json

    assert {"prospective", "returns"} <= set(kit.SUPPLEMENTS)
    digest = hashlib.sha256(b"fixture").hexdigest()
    blobs = {
        "src/exoseeker/system_pins.json": json.dumps(
            {
                "prospective": {
                    "config/prospective.json": digest,
                    "report.json": digest,
                    "t.fits": digest,
                }
            }
        ).encode(),
        "src/exoseeker/returns.json": json.dumps(
            [dict(product="visit.fits", sha256=digest)]
        ).encode(),
        "config/prospective.json": b"fixture",
    }
    monkeypatch.setattr(kit, "_blob", lambda revision, name: blobs[name])
    assert kit._study_files("fixture", {}) == {}
    paths = {
        "results/prospective/report.json": digest,
        "results/returns/visit.fits": digest,
    }
    assert kit._study_files("fixture", paths) == dict(
        prospective=dict(included=1, expected=2), returns=dict(included=1, expected=1)
    )
    for path in [*paths, "results/returns/private.json"]:
        with pytest.raises(ValueError, match="supplement"):
            kit._study_files("fixture", paths | {path: "0" * 64})
    blobs["config/prospective.json"] = b"different"
    with pytest.raises(ValueError, match="protocol"):
        kit._study_files("fixture", paths)


def test_frozen_calibration_sources_and_input_presence(tmp_path, monkeypatch):
    import hashlib
    import sqlite3
    from contextlib import closing

    dbfile = tmp_path / "snapshot/state.sqlite"
    objects = dbfile.parent / "objects"
    objects.mkdir(parents=True)
    with closing(sqlite3.connect(dbfile)) as db:
        assert kit._calibration(tmp_path, "fixture") is None
        db.executescript("""
        PRAGMA user_version=8;
        CREATE TABLE calibration_log(id INTEGER PRIMARY KEY,recipe TEXT);
        CREATE TABLE calibration_files(recipe TEXT,slot INTEGER,payload BLOB);
        """)
        assert kit._calibration(tmp_path, "fixture") is None
        lock = b'name = "exoseeker"\nversion = "project"\nname = "numpy"\nversion = "2"'
        blobs = {name: b"fixture" for name in kit.STUDY_SOURCES.values()}
        blobs["uv.lock"] = lock.replace(b"project", b"v1.8")
        monkeypatch.setattr(kit, "_blob", lambda revision, name: blobs[name])
        digest = hashlib.sha256(b"fixture").hexdigest()
        sources = {key: digest for key in kit.STUDY_SOURCES}
        sources["dependencies_sha256"] = hashlib.sha256(lock).hexdigest()
        payload = kit.encode(
            dict(sources=sources, inputs=[dict(sha256=digest)])
        ).encode()
        recipe = hashlib.sha256(payload).hexdigest()
        db.execute("INSERT INTO calibration_log VALUES(1,?)", (recipe,))
        db.execute("INSERT INTO calibration_files VALUES(?,-4,?)", (recipe, payload))
        db.commit()
    with pytest.raises(ValueError, match="absent"):
        kit._calibration(tmp_path, "fixture")
    (objects / digest).write_bytes(b"fixture")
    assert kit._calibration(tmp_path, "fixture") == recipe
    blobs["experiments/mask_comparison.py"] = b"changed"
    with pytest.raises(ValueError, match="sources"):
        kit._calibration(tmp_path, "fixture")
    blobs["experiments/mask_comparison.py"] = b"fixture"
    blobs["uv.lock"] = lock.replace(b"numpy", b"other")
    with pytest.raises(ValueError, match="dependency"):
        kit._calibration(tmp_path, "fixture")


def test_empty_tls_writer_lock_is_not_a_scientific_input(tmp_path):
    path = tmp_path / ".lock"
    path.touch()
    assert kit.transient("returns_tls", path)
    assert not kit.transient("returns_fit", path)
    path.write_bytes(b"review required")
    assert not kit.transient("returns_tls", path)
    assert not kit.transient("returns_tls", tmp_path / "report.json")


def test_primary_shape_supplement_is_all_or_nothing(monkeypatch):
    import json

    assert "blind" in kit.SUPPLEMENTS
    fixture = {"report.json": "1" * 64, "control.fits": "2" * 64}
    monkeypatch.setattr(kit, "_blob", lambda rev, path: json.dumps(fixture).encode())
    files = {"results/blind/" + k: v for k, v in fixture.items()}
    assert kit._study_files("fixture", files) == dict(
        blind=dict(included=2, expected=2)
    )
    assert kit._study_files("fixture", {}) == {}
    for changed in (
        {"results/blind/report.json": fixture["report.json"]},
        files | {"results/blind/control.fits": "3" * 64},
        files | {"results/blind/draft.csv": "4" * 64},
    ):
        with pytest.raises(ValueError, match="primary-shape"):
            kit._study_files("fixture", changed)


def test_frozen_primary_shape_inventory():
    import json

    def load(name):
        return json.loads((kit.ROOT / "config" / (name + ".json")).read_bytes())

    manifest = load("blind_archive")
    cases = load("blind")["cases"]
    fits = load("blind_pins") | load("blind_calibration_pins")
    assert len(fits) == 24 and len(manifest) == 63
    assert {k: v for k, v in manifest.items() if k.endswith(".fits")} == fits
    assert {f"result-{row['tic']}.json" for row in cases} == {
        k for k in manifest if k.startswith("result-")
    }
    assert {
        "report.json",
        "calibration.json",
        "visits-query.json",
        "visits.json",
    } <= manifest.keys()
