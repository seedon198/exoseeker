import hashlib
import tomllib

import pytest

from scripts import stage_runtime as stage


def raw():
    return tuple(
        (stage.ROOT / name).read_bytes()
        for name in ("pyproject.toml", "uv.lock", "config/runtime-setuptools.toml")
    )


def test_only_setuptools_moves():
    project, lock, table = raw()
    next_project, next_lock = stage.projection(project, lock, table)
    assert next_project.replace(b"setuptools==84.1.0", b"setuptools<81") == project
    assert hashlib.sha256(next_lock).hexdigest() == stage.STAGED

    def packages(data):
        return {p["name"]: p for p in tomllib.loads(data.decode())["package"]}

    before = packages(lock)
    after = packages(next_lock)
    assert before.pop("setuptools")["version"] == "80.10.2"
    assert after.pop("setuptools")["version"] == "84.1.0"
    assert [p for p in after if before[p] != after[p]] == ["exoseeker"]
    assert before.keys() == after.keys()


@pytest.mark.parametrize("index", [0, 1, 2])
def test_drift_refused(index):
    args = list(raw())
    if index == 0:
        args[index] = args[index].replace(b"setuptools<81", b"setuptools")
    else:
        args[index] = b"x" + args[index]
    with pytest.raises(ValueError):
        stage.projection(*args)


def test_existing_or_live_folders_never_updated(tmp_path):
    with pytest.raises(ValueError):
        stage.stage(stage.ROOT / "data")
    with pytest.raises(FileExistsError):
        stage.stage(tmp_path)
    assert not list(tmp_path.iterdir())
