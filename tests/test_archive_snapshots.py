import os
from pathlib import Path

import pytest

from exoseeker.backup import backup, restore
from exoseeker.store import Store
from scripts import archive_snapshots as archive


@pytest.fixture
def copies(tmp_path):
    store = Store(tmp_path / "isolated")
    root = tmp_path.resolve() / "snapshots"
    root.mkdir(mode=0o700)
    for i in range(4):
        store.set("test", str(i))
        backup(store, root).rename(root / f"2026010{i + 1}T000000Z-aabbccdd")
    return root, sorted(root.iterdir())


def test_preview_archive_restore_and_replay(copies, tmp_path):
    root, items = copies
    (root / "unrelated").mkdir()
    plan = archive.archive(root, keep=2)
    assert plan["verified"] == 4 and not (root / "history").exists()
    assert all(i.exists() for i in items)
    applied = archive.archive(root, keep=2, apply=True)
    assert applied == dict(plan, action="archived")
    assert applied["independent_copy"] is False
    assert len(list(root.glob("*/manifest.json"))) == 2
    assert all(i.exists() for i in items[-2:])
    for i, path in enumerate(items[:2]):
        store = Store(restore(root / "history" / path.name, tmp_path / f"restore{i}"))
        assert store.setting("test") == str(i) and not store.verify()
    assert not archive.archive(root, keep=2, apply=True)["selected"]


def test_verify_recent_copies_before_rename(copies):
    root, items = copies
    (items[-1] / "state.sqlite").write_bytes(b"broken test")
    with pytest.raises(ValueError, match="checksum"):
        archive.archive(root, keep=2, apply=True)
    assert all(i.exists() for i in items)


def test_interruption_resumes_without_overwrite(copies, monkeypatch):
    root, items = copies
    original = Path.rename

    def interrupt(path, dest):
        if path == items[1]:
            raise OSError("interruption")
        return original(path, dest)

    with monkeypatch.context() as m:
        m.setattr(Path, "rename", interrupt)
        with pytest.raises(OSError, match="interruption"):
            archive.archive(root, keep=2, apply=True)
    assert (root / "history" / items[0].name).exists()
    assert all(i.exists() for i in items[1:])
    assert len(archive.archive(root, keep=2, apply=True)["selected"]) == 1


def test_no_collisions_links_or_low_keep(copies, tmp_path):
    root, items = copies
    for value in (1, 0, -1, True):
        with pytest.raises(ValueError):
            archive.archive(root, keep=value, apply=True)
    history = root / "history"
    history.symlink_to(tmp_path)
    with pytest.raises(ValueError):
        archive.archive(root, keep=2, apply=True)
    history.unlink()
    history.mkdir(mode=0o700)
    (history / items[1].name).mkdir()
    with pytest.raises(FileExistsError):
        archive.archive(root, keep=2, apply=True)
    assert all(i.exists() for i in items)


def test_private_directory_required(copies):
    root, items = copies
    os.chmod(root, 0o755)
    with pytest.raises(ValueError, match="private"):
        archive.archive(root, keep=2, apply=True)
    assert all(i.exists() for i in items)
