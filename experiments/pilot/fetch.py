"""Retrieve only the 12 named SPOC controls. No scheduling or discovery."""

import argparse
import json
import math
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

import requests

from exoseeker import science
from exoseeker.store import sha, sync_dir

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / "config/pilot.json"
PINS = ROOT / "config/pilot_pins.json"
OUTPUT = ROOT / "results/pilot"
FROZEN = "19e59213b8b438d804ca07954041836706f25c684914ee5148164a5b8a951884"
PIN_DIGEST = "49eb1f217306aaecefacd1730c4f52cd2f9f4e5dd9c8afd14429056e66e1526f"
LIMIT = 4_000_000


def protocol():
    if sha(PROTOCOL) != FROZEN:
        raise ValueError("Use the frozen pilot protocol")
    cfg = json.loads(PROTOCOL.read_bytes())
    if (
        sha(Path(science.__file__)) != cfg["science_sha256"]
        or science.PREP != cfg["prep"]
        or science.GRID != cfg["grid"]
    ):
        raise ValueError("Science source or settings changed")
    names = {case["tic"] for case in cfg["cases"]}
    if len(names) != 12 or names.intersection(cfg["development_tics"]):
        raise ValueError("Unsafe host split")
    return cfg


def location(case):
    n = f"{case['tic']:016d}"
    field = "/".join(n[i : i + 4] for i in range(0, 16, 4))
    return f"https://stpubdata.s3.us-east-1.amazonaws.com/tess/public/tid/s{case['sector']:04d}/{field}/{case['product']}"


def check(path, case, digest):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= LIMIT:
        raise ValueError("Unsafe FITS cache")
    checksum = sha(path)
    if digest and checksum != digest:
        raise ValueError("Changed pilot bytes")
    meta = science.validate(path, case["tic"], case["sector"])
    if not math.isclose(meta["TIMEDEL"] * 86400, 120, abs_tol=0.01):
        raise ValueError("Expected two-minute cadence")
    return checksum


def transfer(client, case, path, digest):
    """Keep a partial only for a registered product. Never clobber a previous file."""
    if path.exists():
        return check(path, case, digest)
    tmp = path.with_suffix(".part")
    if tmp.is_symlink():
        raise ValueError("Unexpected symlink")
    start = tmp.stat().st_size if tmp.exists() else 0
    if start > LIMIT:
        raise ValueError("Oversize partial")
    headers = {"Accept-Encoding": "identity"}
    if start:
        headers["Range"] = f"bytes={start}-"
    with client.get(
        location(case),
        headers=headers,
        timeout=(8, 25),
        stream=True,
        allow_redirects=False,
    ) as response:
        if response.status_code == 206 and start:
            span = re.fullmatch(
                r"bytes (\d+)-(\d+)/(\d+)", response.headers.get("Content-Range", "")
            )
            if not span or int(span[1]) != start or int(span[2]) + 1 != int(span[3]):
                raise ValueError("Inconsistent partial content")
            total = int(span[3])
        elif response.status_code == 200:
            start = 0
            total = int(response.headers.get("Content-Length", 0))
        elif response.status_code == 416 and start:
            total = start  # Crash just before verification. The full FITS checks below still apply.
        else:
            raise OSError(f"Unexpected HTTP result {response.status_code}")
        if not 0 < total <= LIMIT:
            raise ValueError("Unsafe byte count")
        if response.status_code != 416:
            with tmp.open("ab" if start else "wb") as out:
                for block in response.iter_content(65536):
                    if len(block) + out.tell() > total:
                        raise ValueError("Excess archive content")
                    out.write(block)
                out.flush()
                os.fsync(out.fileno())
        if tmp.stat().st_size != total:
            raise OSError("Truncated product")
    checksum = check(tmp, case, digest)
    os.link(tmp, path)
    tmp.unlink()
    sync_dir(path.parent)
    return checksum


def publish(path, content):
    if path.exists():
        if path.is_symlink() or path.read_bytes() != content:
            raise ValueError(f"Immutable output differs at {path}")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent) as f:
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
        if Path(f.name).read_bytes() != content:
            raise OSError("Staging verification failed")
        os.link(f.name, path)
        sync_dir(path.parent)


def product_pins():
    cases = protocol()["cases"]
    if sha(PINS) != PIN_DIGEST:
        raise ValueError("Product pins changed")
    pins = json.loads(PINS.read_bytes())
    if sorted(pins) != sorted(c["product"] for c in cases):
        raise ValueError("Incomplete pilot pins")
    return pins


def fetch(out):
    return retrieve(out, protocol()["cases"], product_pins())


def retrieve(out, cases, pins):
    out.mkdir(parents=True, exist_ok=True)
    failed = []
    found = {}
    with requests.Session() as client:
        client.trust_env = False
        for c in cases:
            name = c["product"]
            if shutil.disk_usage(out).free < 2**30:
                raise OSError("Low disk reserve")
            for attempt in range(2):
                try:
                    if not (out / name).exists():
                        time.sleep(1 + attempt * 4)
                    found[name] = transfer(client, c, out / name, pins.get(name))
                    print("verified", c["tic"], flush=True)
                    break
                except (requests.RequestException, OSError) as exc:
                    print(c["tic"], exc, flush=True)
            else:
                failed.append(name)
    if failed:
        raise OSError(f"Unresolved inputs {failed}")
    return found


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUTPUT)
    fetch(parser.parse_args().output)
