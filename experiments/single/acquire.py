"""Download only the frozen public Sector 19 SPOC product, once."""

import hashlib
from datetime import UTC, datetime

import requests

from .files import CFG, OUTPUT, PRODUCT, PROTOCOL, init, publish, read, save


def verify(raw):
    # Compare with this particular single-part S3 ETag for transport checking.
    if (
        len(raw) != CFG["bytes"]
        or hashlib.sha256(raw).hexdigest() != PRODUCT
        or hashlib.md5(raw, usedforsecurity=False).hexdigest() != CFG["etag"]
    ):
        raise ValueError("Unexpected bytes for pinned archive product")
    return hashlib.sha256(raw).hexdigest()


def acquire():
    init()
    path = OUTPUT / CFG["product"]
    if not path.exists() and not path.is_symlink():
        with requests.Session() as session:
            session.trust_env = False
            with session.get(
                CFG["source"],
                headers={"Accept-Encoding": "identity"},
                timeout=(10, 30),
                allow_redirects=False,
                stream=True,
            ) as resp:
                if (
                    resp.status_code != 200
                    or int(resp.headers.get("Content-Length", "0")) != CFG["bytes"]
                    or resp.headers.get("ETag", "").strip('"') != CFG["etag"]
                ):
                    raise ValueError("Archive metadata differs from HEAD")
                raw = resp.raw.read(CFG["bytes"] + 1)
                receipt = dict(
                    protocol=PROTOCOL,
                    source=CFG["source"],
                    accessed_utc=datetime.now(UTC).isoformat(),
                    last_modified=resp.headers.get("Last-Modified"),
                    bytes=len(raw),
                    sha256_product=verify(raw),
                )
        publish(path, raw)
        save(OUTPUT / "receipt.json", receipt)
    return verify(read(path, limit=CFG["bytes"]))


if __name__ == "__main__":
    print(acquire())
