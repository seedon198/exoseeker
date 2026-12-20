"""Compare installed public runtime pins with PyPI and OSV advisory records."""

import argparse
import hashlib
import json
import re
import time
import tomllib
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

import requests

LOCK = Path(__file__).resolve().parents[1] / "uv.lock"
OSV = "https://api.osv.dev/v1/querybatch"
MAX_BYTES = 1024 * 1024
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,199}")


def runtime(lock):
    """Follow only unconditional runtime edges in the current single-version lock."""
    packages = tomllib.loads(lock.decode("utf-8"))["package"]
    names = {p["name"]: p for p in packages}
    if len(names) != len(packages) or names["exoseeker"]["source"] != {"editable": "."}:
        raise ValueError("Expected one local package and single-version dependencies")
    pending = list(names["exoseeker"]["dependencies"])
    pins = {}
    while pending:
        edge = pending.pop()
        if edge.keys() != {"name"}:
            raise ValueError("Review conditional dependencies before querying")
        name = edge["name"]
        if name in pins:
            continue
        p = names[name]
        if (
            p["source"] != {"registry": "https://pypi.org/simple"}
            or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name)
            or not re.fullmatch(r"[0-9][a-zA-Z0-9.]*", p["version"])
        ):
            raise ValueError("Unexpected package source, name or version")
        if metadata.version(name) != p["version"]:
            raise ValueError("Installed versions differ from lock")
        pins[name] = p["version"]
        pending.extend(p.get("dependencies", []))
    if not 1 <= len(pins) <= 64:
        raise ValueError("Unexpected query size")
    return sorted(pins.items())


def fetch(session, url, payload=None):
    started = time.monotonic()
    with session.request(
        "GET" if payload is None else "POST",
        url,
        json=payload,
        stream=True,
        timeout=(5, 12),
        allow_redirects=False,
    ) as r:
        if (
            r.status_code != 200
            or r.headers.get("Content-Type", "").split(";")[0] != "application/json"
            or r.headers.get("Content-Encoding", "identity") != "identity"
            or int(r.headers.get("Content-Length", 0)) > MAX_BYTES
        ):
            raise ValueError("Unexpected response")
        body = bytearray()
        for chunk in r.iter_content(32768):
            if time.monotonic() - started > 25 or len(body) + len(chunk) > MAX_BYTES:
                raise ValueError("Response limit")
            body.extend(chunk)
    data = json.loads(body)
    if not isinstance(data, dict):
        raise ValueError("Unexpected format")
    return data, hashlib.sha256(body).hexdigest()


def identifiers(items):
    if not isinstance(items, list) or any(
        not isinstance(item, dict)
        or not isinstance(item.get("id"), str)
        or not ID.fullmatch(item["id"])
        for item in items
    ):
        raise ValueError("Missing advisory identifiers")
    return sorted(set(item["id"] for item in items))


def release(data, name, version):
    info = data["info"]
    if (
        not isinstance(info, dict)
        or re.sub(r"[-_.]+", "-", info["name"]).lower() != name
        or info["version"] != version
        or type(data["last_serial"]) is not int
    ):
        raise ValueError("Unexpected release")
    records = data["vulnerabilities"]
    identifiers(records)
    active = []
    for item in records:
        if item.get("withdrawn") is None:
            active.append(item)
        elif (
            not isinstance(item["withdrawn"], str)
            or not datetime.fromisoformat(item["withdrawn"]).tzinfo
        ):
            raise ValueError("Invalid withdrawal")
    return dict(
        serial=data["last_serial"],
        ids=identifiers(active),
        withdrawn=len(records) - len(active),
    )


def batch(data, count):
    rows = data["results"]
    if (
        not isinstance(rows, list)
        or len(rows) != count
        or any(not isinstance(r, dict) or r.keys() - {"vulns"} for r in rows)
    ):
        # Also fail closed on pagination. Never silently drop another page.
        raise ValueError("Incomplete OSV response")
    return [identifiers(r.get("vulns", [])) for r in rows]


def audit(lock, online):
    pins = runtime(lock)
    rows = [dict(package=name, version=v) for name, v in pins]
    result = dict(
        checked_utc=datetime.now(UTC).isoformat(),
        lock_sha256=hashlib.sha256(lock).hexdigest(),
        mode="online" if online else "inventory only",
        runtime=rows,
    )
    if not online:
        return result
    errors = (requests.RequestException, ValueError, KeyError, TypeError)
    with requests.Session() as session:
        session.trust_env = False
        session.headers.update(
            {
                "User-Agent": "public-python-audit/1.0",
                "Accept": "application/json",
                "Accept-Encoding": "identity",
            }
        )
        payload = {
            "queries": [
                {"package": {"name": n, "ecosystem": "PyPI"}, "version": v}
                for n, v in pins
            ]
        }
        try:
            data, digest = fetch(session, OSV, payload)
            found = batch(data, len(rows))
            result["osv_response_sha256"] = digest
            for row, ids in zip(rows, found, strict=True):
                row["osv_ids"] = ids
        except errors as exc:
            result["osv_error"] = type(exc).__name__
        deadline = time.monotonic() + 120
        for row in rows:
            if time.monotonic() > deadline:
                break
            name, version = row["package"], row["version"]
            try:
                url = f"https://pypi.org/pypi/{name}/{version}/json"
                data, digest = fetch(session, url)
                row["pypi"] = release(data, name, version) | dict(
                    response_sha256=digest
                )
            except errors as exc:
                row["pypi_error"] = type(exc).__name__
                break
            time.sleep(0.25)
    result["complete"] = all("osv_ids" in r and "pypi" in r for r in rows)
    result["packages_with_matches"] = [
        r["package"] for r in rows if r.get("osv_ids") or r.get("pypi", {}).get("ids")
    ]
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--online",
        action="store_true",
        help="Send public runtime names and versions to PyPI and OSV",
    )
    args = parser.parse_args(argv)
    try:
        result = audit(LOCK.read_bytes(), args.online)
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        metadata.PackageNotFoundError,
    ) as exc:
        print(json.dumps(dict(error=type(exc).__name__)))
        return 2
    print(json.dumps(result, sort_keys=True))
    if args.online and not result["complete"]:
        return 2
    return int(bool(result.get("packages_with_matches")))


if __name__ == "__main__":
    raise SystemExit(main())
