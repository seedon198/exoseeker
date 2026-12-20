import hashlib
import json
from pathlib import Path

import pytest

from exoseeker.backup import backup
from exoseeker.store import Store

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


@pytest.fixture()
def repository(tmp_path, monkeypatch):
    """A private Git fixture with no operational data or real software bundles."""
    root = tmp_path / "repo"
    package = root / "src/exoseeker"
    package.mkdir(parents=True)
    monkeypatch.setattr(kit, "ROOT", root)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    kit.git("init", "--quiet")
    kit.git("config", "user.name", "Kit test")
    kit.git("config", "user.email", "fixture@example.invalid")
    (package / "store.py").write_bytes(b"# fixture store")
    (package / "api.py").write_bytes(b"# fixture API")
    kit.git("add", "src")
    kit.git("commit", "-qm", "Fixture worker")
    worker = kit.git("rev-parse", "HEAD")
    snapshot = backup(Store(tmp_path / "empty"), tmp_path / "copies", record=False)
    index = snapshot / "manifest.json"
    manifest = json.loads(index.read_bytes())
    manifest["environment"]["source"] = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in package.glob("*.py")
    }
    index.write_text(kit.encode(manifest))
    return package, snapshot, worker


def test_worker_revision_requires_explicit_ancestor_and_exact_sources(
    repository, tmp_path, monkeypatch
):
    package, snapshot, worker = repository
    destination = tmp_path / "fixture-kit"
    (package / "api.py").write_bytes(b"# changed API")
    kit.git("commit", "-qam", "New API")
    changed = kit.git("rev-parse", "HEAD")
    with pytest.raises(ValueError, match="api.py"):
        kit.build(snapshot, destination)
    (package / "casebook.py").write_bytes(b"# new module")
    kit.git("add", "src")
    kit.git("commit", "-qm", "New module")
    current = kit.git("rev-parse", "HEAD")
    with pytest.raises(ValueError, match="inventory"):
        kit.build(snapshot, destination)
    with pytest.raises(ValueError, match="api.py"):
        kit.build(snapshot, destination, worker_revision=changed)
    # This orphan has byte-identical sources, but belongs to no bundled branch.
    orphan = kit.git("commit-tree", worker + "^{tree}", "-m", "Unrelated history")
    with pytest.raises(ValueError, match="ancestor"):
        kit.build(snapshot, destination, worker_revision=orphan)
    for invalid in ["HEAD", "HEAD~2", "", "--all", "1" * 41]:
        with pytest.raises(ValueError):
            kit.build(snapshot, destination, worker_revision=invalid)
    assert not destination.exists()
    result = kit.build(snapshot, destination, worker_revision=worker[:12])
    assert result["revision"] == current
    assert result["worker_revision"] == worker
    assert kit.verify(destination) == result
    detached = tmp_path / "detached"
    kit.git("clone", "--quiet", destination / "code.bundle", detached)
    with monkeypatch.context() as isolated:
        isolated.setattr(kit, "ROOT", detached)
        assert kit.verify(destination) == result
    index = destination / "RECOVERY.json"
    manifest = json.loads(index.read_bytes())
    assert manifest["schema"] == kit.V2
    assert manifest["worker_revision"] == worker
    for invalid in [None, orphan, changed, current]:
        index.write_text(kit.encode(manifest | dict(worker_revision=invalid)))
        with pytest.raises(ValueError):
            kit.verify(destination)
    del manifest["worker_revision"]
    index.write_text(kit.encode(manifest))
    with pytest.raises(ValueError, match="worker revision"):
        kit.verify(destination)


def test_original_kits_match_only_head_and_aliases_are_exact(repository, tmp_path):
    _, snapshot, worker = repository
    index = snapshot / "manifest.json"
    manifest = json.loads(index.read_bytes())
    sources = manifest["environment"]["source"]
    original = sources["api.py"]
    sources["api 2.py"] = original
    index.write_text(kit.encode(manifest))
    destination = tmp_path / "original"
    result = kit.build(snapshot, destination)
    assert result["revision"] == worker == result["worker_revision"]
    assert result["duplicate_files"] == {"api 2.py": "api.py"}
    index = destination / "RECOVERY.json"
    manifest = json.loads(index.read_bytes())
    assert manifest["schema"] == kit.V1 and "worker_revision" not in manifest
    index.write_text(kit.encode(manifest | dict(worker_revision=worker)))
    with pytest.raises(ValueError, match="Unexpected worker"):
        kit.verify(destination)
    with pytest.raises(ValueError, match="inventory"):
        kit._worker_sources(worker, sources | {"extra.py": original})
    with pytest.raises(ValueError, match="inventory"):
        kit._worker_sources(worker, {})
    with pytest.raises(ValueError, match="divergent"):
        kit._worker_sources(worker, sources | {"api 2.py": "0" * 64})
