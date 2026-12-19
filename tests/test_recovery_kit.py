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
