"""Check a trusted ExoSeeker snapshot. Copy only to an explicit independent mount."""

import argparse
import fcntl
import json
import os
import plistlib
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from exoseeker.backup import check_snapshot, finish
from exoseeker.store import sha

RESERVE = 2**30


def _diskutil(*args):
    raw = subprocess.check_output(["/usr/sbin/diskutil", *args], timeout=15)
    return plistlib.loads(raw)


def _darwin_disk(path):
    # st_dev identifies the data volume even across a macOS firmlink.
    device = path.stat().st_dev
    nodes = [p for p in Path("/dev").glob("disk[0-9]*") if p.stat().st_rdev == device]
    if len(nodes) != 1:
        raise ValueError("Cannot identify physical device")
    info = _diskutil("info", "-plist", str(nodes[0]))
    if info.get("FilesystemName") == "APFS":
        parents = {
            _diskutil("info", "-plist", item["APFSPhysicalStore"])["ParentWholeDisk"]
            for item in info["APFSPhysicalStores"]
        }
    else:
        parents = {info["ParentWholeDisk"]}
    return parents, info["MountPoint"]


def _independent(source, volume):
    device = volume.stat().st_dev
    if source.stat().st_dev == device:
        raise ValueError("The mirror must use a separate device")
    if sys.platform != "darwin":
        raise ValueError("Independent physical device detection requires macOS")
    origin, _ = _darwin_disk(source)
    destination, mounted = _darwin_disk(volume)
    physical = set(_diskutil("list", "-plist", "physical")["WholeDisks"])
    external = set(_diskutil("list", "-plist", "external", "physical")["WholeDisks"])
    if (
        not origin
        or not destination
        or not origin <= physical
        or not destination <= external
        or origin & destination
        or Path(mounted) != volume
        or volume.stat().st_dev != device
    ):
        raise ValueError("Need a distinct mounted external physical disk")
    return device


def inspect_snapshot(path):
    if path.is_symlink() or not path.is_dir():
        raise ValueError("Use a trusted snapshot directory")
    if {p.name for p in path.iterdir()} != {"objects", "manifest.json", "state.sqlite"}:
        raise ValueError("Unexpected snapshot layout")
    objects = path / "objects"
    if objects.is_symlink() or not objects.is_dir():
        raise ValueError("Unexpected object directory")
    names = set()
    for item in objects.iterdir():
        if not re.fullmatch("[0-9a-f]{64}", item.name):
            raise ValueError("Unexpected object name")
        names.add(item.name)
    files = [path / "manifest.json", path / "state.sqlite"] + [
        objects / key for key in sorted(names)
    ]
    size = 0
    device = path.stat().st_dev
    if objects.stat().st_dev != device:
        raise ValueError("Unexpected object volume")
    for item in files:
        meta = item.lstat()
        if not stat.S_ISREG(meta.st_mode) or meta.st_dev != device:
            raise ValueError("Unexpected snapshot file or link")
        size += meta.st_size
    if set(check_snapshot(path)["objects"]) != names:
        raise ValueError("Unexpected snapshot objects")
    return dict(
        snapshot=path.name,
        bytes=size,
        files=len(files),
        manifest_sha256=sha(path / "manifest.json"),
    ), files


def _private(path, device):
    info = path.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_mode & 0o077
        or info.st_dev != device
    ):
        raise ValueError("Use a private user-owned directory on the selected volume")


def _matches(folder, record):
    actual, _ = inspect_snapshot(folder)
    if actual["manifest_sha256"] != record["manifest_sha256"]:
        raise ValueError("Existing snapshot differs from source")


def mirror(snapshot, volume=None, *, copy=False):
    """Dry run by default. Never remove partial or existing copies."""
    source = Path(snapshot).absolute()
    record, files = inspect_snapshot(source)
    if volume is None:
        if copy:
            raise ValueError("--copy requires --volume")
        return dict(record, status="source verified")
    volume = Path(volume)
    if (
        not volume.is_absolute()
        or volume != volume.resolve(strict=True)
        or not volume.is_dir()
    ):
        raise ValueError("Provide an absolute physical volume mount point")
    if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}", source.name):
        raise ValueError("Use the original snapshot name")
    device = _independent(source, volume)
    parent = volume / "ExoSeeker"
    target = parent / source.name
    record["destination"] = str(target)
    if os.path.lexists(parent):
        _private(parent, device)
        if os.path.lexists(target):
            _private(target, device)
            _matches(target, record)
            return dict(record, status="existing mirror verified")
    if shutil.disk_usage(volume).free < record["bytes"] + RESERVE:
        raise OSError("Insufficient space for mirror and reserve")
    if not copy:
        return dict(record, status="ready to copy")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    mount = os.open(volume, flags)
    try:
        if os.fstat(mount).st_dev != device:
            raise OSError("Volume changed before copy")
        try:
            os.mkdir(parent.name, mode=0o700, dir_fd=mount)
        except FileExistsError:
            pass
        else:
            os.fsync(mount)
        _private(parent, device)
        fd = os.open(parent.name, flags, dir_fd=mount)
    finally:
        os.close(mount)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if os.path.lexists(target):
            raise FileExistsError(target)
        stage = Path(tempfile.mkdtemp(prefix=".partial-", dir=parent))
        _private(stage, device)
        (stage / "objects").mkdir(mode=0o700)
        for item in files:
            with (
                os.fdopen(os.open(item, os.O_RDONLY | os.O_NOFOLLOW), "rb") as src,
                (stage / item.relative_to(source)).open("xb") as dst,
            ):
                shutil.copyfileobj(src, dst, length=65536)
        _matches(stage, record)
        if _independent(source, volume) != device or os.path.lexists(target):
            raise OSError("Destination changed during copy")
        finish(stage, target)
        _matches(target, record)
    finally:
        os.close(fd)
    return dict(record, status="copied and verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--volume", type=Path)
    parser.add_argument(
        "--copy", action="store_true", help="Copy after successful checks"
    )
    args = parser.parse_args()
    os.umask(0o077)
    try:
        print(json.dumps(mirror(args.snapshot, args.volume, copy=args.copy), indent=2))
    except (
        OSError,
        ValueError,
        KeyError,
        sqlite3.Error,
        subprocess.SubprocessError,
    ) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
