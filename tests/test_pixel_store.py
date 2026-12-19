"""Pixel preservation checks use scratch stores only, never archive requests."""

import hashlib
import json
import os
import shutil
from pathlib import Path

import pytest

from exoseeker import evidence as ev
from exoseeker.backup import backup, restore
from exoseeker.pipeline import CONTROLS, schedule
from exoseeker.store import Store, sha


def fixture_run(tmp_path):
    store = Store(tmp_path / "scratch")
    key = schedule(store, 9054370, [2])
    digest = hashlib.sha256(b"fixture report").hexdigest()
    store.artifact(digest).write_bytes(b"fixture report")
    with store.db(True) as db:
        db.execute(
            "UPDATE jobs SET state='completed',digest=? WHERE id=?", (digest, key)
        )
    (store.root / "pixels").mkdir()
    return store, key


def write_record(tmp_path, record):
    raw = json.dumps(record).encode()
    path = tmp_path / (hashlib.sha256(raw).hexdigest() + ".json")
    path.write_bytes(raw)
    return path


@pytest.fixture
def scratch(tmp_path, monkeypatch):
    store, key = fixture_run(tmp_path)
    named = store.root / "pixels" / ev.PIXEL_PRODUCT
    named.write_bytes(b"fixture only")
    monkeypatch.setattr(ev, "PIXEL_SHA256", sha(named))
    monkeypatch.setattr(ev, "PIXEL_BYTES", named.stat().st_size)
    control = CONTROLS["9054370"]
    field = b"fixture field"
    digest = hashlib.sha256(field).hexdigest()
    with store.db(True) as db:
        db.execute(
            "INSERT INTO analysis_evidence VALUES(?, 'Gaia DR3', ?, 0)", (digest, field)
        )
        db.execute("INSERT INTO evidence_links VALUES(?, ?, 'fixture')", (key, digest))
    record = dict(
        schema="exoseeker.pixel_control.v1",
        tic=9054370,
        sector=2,
        reference=control["reference"],
        code_sha256="fixture",
        limitation="fixture",
        lightcurve_sha256=next(iter(control["products"].values())),
        gaia_sha256=digest,
        tpf_sha256=ev.PIXEL_SHA256,
        aperture=[[True]],
        events=[dict(image_e_per_s=[[1.0]])],
    )
    return store, named, record


@pytest.mark.parametrize("legacy", [False, True])
def test_independent_pixel_copies(tmp_path, scratch, legacy):
    store, named, record = scratch
    archived = store.artifact(ev.PIXEL_SHA256)
    if legacy:
        os.link(named, archived)
    path = write_record(tmp_path, record)
    assert ev.ingest_pixels(store, path)["has_pixels"]
    assert not archived.samefile(named)
    inode = archived.stat().st_ino
    ev.ingest_pixels(store, path)
    assert archived.stat().st_ino == inode
    named.write_bytes(b"scratch modification")
    assert store.verify() == []
    restored = Store(
        restore(backup(store, tmp_path / "backups"), tmp_path / "restored")
    )
    cache = restored.root / "pixels" / ev.PIXEL_PRODUCT
    assert sha(cache) == ev.PIXEL_SHA256
    assert not cache.samefile(restored.artifact(ev.PIXEL_SHA256))
    cache.write_bytes(b"second modification")
    assert restored.verify() == []


def test_enforce_control_and_gaia(tmp_path, scratch):
    store, named, record = scratch
    path = write_record(tmp_path, record)
    original = named.read_bytes()
    named.write_bytes(b"arbitrary source")
    with pytest.raises(ValueError, match="Unpinned"):
        ev.ingest_pixels(
            store, write_record(tmp_path, record | dict(tpf_sha256=sha(named)))
        )
    with pytest.raises(ValueError, match="source pixel"):
        ev.ingest_pixels(store, path)
    named.write_bytes(original)
    with store.db(True) as db:
        db.execute("UPDATE analysis_evidence SET algorithm='TLS'")
    with pytest.raises(ValueError, match="Gaia"):
        ev.ingest_pixels(store, path)
    assert not store.artifact(ev.PIXEL_SHA256).exists()


def test_interrupted_publication(tmp_path, scratch, monkeypatch):
    store, named, record = scratch

    def cut_short(source, destination):
        destination.write_bytes(source.read_bytes()[:-1])

    monkeypatch.setattr(ev.shutil, "copyfile", cut_short)
    with pytest.raises(ValueError, match="source pixel"):
        ev.ingest_pixels(store, write_record(tmp_path, record))
    assert sha(named) == ev.PIXEL_SHA256
    assert not store.artifact(ev.PIXEL_SHA256).exists()
    with store.db() as db:
        assert not db.execute("SELECT 1 FROM source_assets").fetchone()


def test_real_pixel_pin_offline(tmp_path):
    root = Path(__file__).resolve().parents[1]
    source = root / "data" / "pixels" / ev.PIXEL_PRODUCT
    field = root / "results" / "gaia" / "9054370.json"
    if not source.is_file() or not field.is_file():
        pytest.skip("Optional control files unavailable")
    paths = [
        p
        for p in (root / "results" / "pixels").glob("*.json")
        if json.loads(p.read_bytes()).get("tpf_sha256") == ev.PIXEL_SHA256
        and json.loads(p.read_bytes()).get("gaia_sha256") == sha(field)
    ]
    if not paths:
        pytest.skip("No pixel diagnostic for the local Gaia extract")
    store, _ = fixture_run(tmp_path)
    cache = store.root / "pixels" / ev.PIXEL_PRODUCT
    shutil.copyfile(source, cache)
    ev.ingest_gaia(store, field)
    assert ev.ingest_pixels(store, paths[0])["has_pixels"]
    assert not store.artifact(ev.PIXEL_SHA256).samefile(cache)
    assert store.verify() == []
