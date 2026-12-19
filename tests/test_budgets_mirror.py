"""Rehearse backup mirroring on temporary directories. Never use real external storage."""

from types import SimpleNamespace

import pytest

from exoseeker.backup import backup, restore
from exoseeker.store import Store
from scripts import mirror_backup as mb


@pytest.fixture
def snapshot(tmp_path):
    source = Store(tmp_path / "store")
    source.set("origin", "private test")
    with source.db(True) as db:
        source.enqueue(db, 1, "validate", {"fixture": True})
    output = source.objects / "test.part"
    output.write_bytes(b"software test only")
    source.publish(source.claim(), output)
    return backup(source, tmp_path / "snapshots")


@pytest.fixture
def volume(tmp_path):
    path = tmp_path.resolve() / "dummy-disk"
    path.mkdir(mode=0o700)
    return path


@pytest.fixture
def simulate_disk(monkeypatch):
    monkeypatch.setattr(mb, "_independent", lambda src, volume: volume.stat().st_dev)


def test_default_is_read_only_and_real_same_disk_rejected(snapshot, volume):
    assert mb.mirror(snapshot)["status"] == "source verified"
    with pytest.raises(ValueError, match="--volume"):
        mb.mirror(snapshot, copy=True)
    with pytest.raises(ValueError, match="separate device"):
        mb.mirror(snapshot, volume, copy=True)
    assert not list(volume.iterdir())


def test_rehearsal_restore_and_existing_copy_integrity(
    tmp_path, snapshot, volume, simulate_disk
):
    assert mb.mirror(snapshot, volume)["status"] == "ready to copy"
    assert not list(volume.iterdir())
    result = mb.mirror(snapshot, volume, copy=True)
    target = volume / "ExoSeeker" / snapshot.name
    assert result["status"] == "copied and verified"
    recovered = Store(restore(target, tmp_path / "restored"))
    assert recovered.setting("origin") == "private test"
    assert not recovered.verify() and result["files"] == 3
    assert (
        mb.mirror(snapshot, volume, copy=True)["status"] == "existing mirror verified"
    )
    (target / "state.sqlite").write_bytes(b"bad")
    with pytest.raises(ValueError, match="checksum"):
        mb.mirror(snapshot, volume, copy=True)
    assert (target / "state.sqlite").read_bytes() == b"bad"


def test_low_disk_and_symlink_rejected(
    tmp_path, snapshot, volume, simulate_disk, monkeypatch
):
    monkeypatch.setattr(mb.shutil, "disk_usage", lambda p: SimpleNamespace(free=1))
    with pytest.raises(OSError, match="space"):
        mb.mirror(snapshot, volume, copy=True)
    assert not list(volume.iterdir())
    (volume / "ExoSeeker").symlink_to(tmp_path)
    with pytest.raises(ValueError, match="private"):
        mb.mirror(snapshot, volume, copy=True)
    (snapshot / "objects" / ("a" * 64)).symlink_to(snapshot / "state.sqlite")
    with pytest.raises(ValueError, match="link"):
        mb.mirror(snapshot)


def test_interrupted_copy_preserves_source_and_never_publishes(
    snapshot, volume, simulate_disk, monkeypatch
):
    def interrupt(*args, **kwargs):
        raise OSError("interrupted")

    monkeypatch.setattr(mb.shutil, "copyfileobj", interrupt)
    with pytest.raises(OSError, match="interrupted"):
        mb.mirror(snapshot, volume, copy=True)
    assert not (volume / "ExoSeeker" / snapshot.name).exists()
    assert len(list((volume / "ExoSeeker").glob(".partial-*"))) == 1
    assert mb.mirror(snapshot)["status"] == "source verified"


def test_apfs_container_requires_distinct_physical_media(monkeypatch, volume):
    src = SimpleNamespace(stat=lambda: SimpleNamespace(st_dev=-1))
    monkeypatch.setattr(mb, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(mb, "_diskutil", lambda *a: dict(WholeDisks=["disk0", "disk2"]))
    monkeypatch.setattr(mb, "_darwin_disk", lambda p: ({"disk0"}, str(volume)))
    with pytest.raises(ValueError, match="distinct"):
        mb._independent(src, volume)
    monkeypatch.setattr(
        mb, "_darwin_disk", lambda p: ({"disk0" if p is src else "disk2"}, str(volume))
    )
    assert mb._independent(src, volume) == volume.stat().st_dev
    with pytest.raises(ValueError, match="distinct"):
        mb._independent(src, volume.parent)
