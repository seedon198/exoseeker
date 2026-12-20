"""No open-ended target acquisition. Only checksum-pinned TESS controls are eligible."""

import json
import re
import shutil
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import numpy as np
import requests

from . import budgets, diagnostics, science
from .store import encode, identity, sha

CONTROLS = json.loads(Path(__file__).with_name("controls.json").read_text())
RETURNS = json.loads(Path(__file__).with_name("returns.json").read_text())


def pins(tic):
    return CONTROLS[str(tic)]["products"] | {
        p["product"]: p["sha256"] for p in RETURNS if p["tic"] == int(tic)
    }


BASE = "https://mast.stsci.edu/api/v0.1/Download/file/?uri=mast:TESS/product/"
MAX_BYTES = 8 * 1024 * 1024
HOSTS = {
    "mast.stsci.edu",
    "stpubdata.s3.us-east-1.amazonaws.com",
    "stpubdata.s3.amazonaws.com",
}


def schedule(store, tic, sectors=None, grid=None, reference=None):
    control = CONTROLS[str(tic)]
    products = control["products"]
    ref = reference or control["reference"]
    with store.db(True) as db:
        return stage_graph(store, db, tic, products, ref, sectors, grid)


def stage_graph(store, db, tic, products, ref, sectors, grid):
    """Attach a whole stage graph in the transaction recording its admission."""
    configs = []
    validated = []
    processed = []
    original = []

    def add(stage, cfg, *parents):
        return store.enqueue(db, tic, stage, cfg, parents)

    for name, digest in sorted(products.items()):
        sector = int(name.split("-")[1][1:])
        if sectors is not None and sector not in sectors:
            continue
        config = dict(name=name, sha256=digest, sector=sector, url=BASE + name)
        configs.append(config)
        raw = add("download", config)
        val = add("validate", {"sector": sector}, raw)
        original.append(raw)
        validated.append(val)
        processed.append(add("preprocess", science.PREP, raw, val))
    if not configs or (sectors and {c["sector"] for c in configs} != set(sectors)):
        raise ValueError("Outside approved control sectors")
    curve = add("combine", {}, *processed)
    peak = add("search", grid or science.GRID, curve)
    signal = add("vet", {}, curve, peak)
    match = add("compare", dict(reference=ref, limits=science.CHECK), signal)
    report = add("report", {}, match, curve, peak, *validated)
    manifest = dict(tic=tic, products=configs, reference=ref, sample="development")
    db.execute(
        "INSERT OR IGNORE INTO runs VALUES(?,?,?)",
        (report, encode(manifest), time.time()),
    )
    extra = add("diagnostics", diagnostics.CONFIG, signal, *original)
    db.execute("INSERT OR IGNORE INTO run_diagnostics VALUES(?,?)", (report, extra))
    return report


def download(config, path, *, store=None, budget=None):
    name = config["name"]
    if not any(pins(tic).get(name) == config["sha256"] for tic in CONTROLS):
        raise ValueError("Unapproved product")
    if store:
        local = store.artifact(config["sha256"])
        if (
            local.is_file()
            and not local.is_symlink()
            and sha(local) == config["sha256"]
        ):
            shutil.copyfile(local, path)
            if sha(path) != config["sha256"]:
                raise OSError("Damaged local product")
            return
    offset = path.stat().st_size if path.exists() else 0
    if offset and sha(path) == config["sha256"]:
        return
    headers = {"Accept-Encoding": "identity"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    url = BASE + name
    with requests.Session() as client:
        client.trust_env = False
        for _ in range(4):
            parsed = urlparse(url)
            if parsed.scheme != "https" or parsed.netloc not in HOSTS:
                raise ValueError("Unexpected archive redirect")
            if budget:
                budgets.wait_request(store, budget)
            with client.get(
                url,
                headers=headers,
                allow_redirects=False,
                stream=True,
                timeout=(12, 35),
            ) as reply:
                if reply.is_redirect:
                    url = urljoin(url, reply.headers["location"])
                    continue
                if offset and reply.status_code == 416:
                    path.unlink(missing_ok=True)
                    raise OSError("Expired range, retry from byte zero")
                reply.raise_for_status()
                length = int(reply.headers.get("Content-Length", "0"))
                if length > MAX_BYTES:
                    raise ValueError("Product exceeds limit")
                if reply.status_code == 206 and offset:
                    span = re.fullmatch(
                        r"bytes ([0-9]+)-([0-9]+)/([0-9]+)",
                        reply.headers.get("Content-Range", ""),
                    )
                    if not span:
                        raise ValueError("Missing Content-Range")
                    start, end, total = map(int, span.groups())
                    if (
                        start != offset
                        or end + 1 != total
                        or total > MAX_BYTES
                        or total <= offset
                    ):
                        raise ValueError("Inconsistent Content-Range")
                elif reply.status_code == 200:
                    offset = 0
                else:
                    raise ValueError("Unexpected download response")
                with path.open("ab" if offset else "wb") as f:
                    blocks = (
                        budgets.chunks(
                            store, budget, reply, max_bytes=MAX_BYTES - offset
                        )
                        if budget
                        else reply.iter_content(65536)
                    )
                    for chunk in blocks:
                        if f.tell() + len(chunk) > MAX_BYTES:
                            raise ValueError("Product exceeds limit")
                        f.write(chunk)
                if sha(path) != config["sha256"]:
                    if offset:
                        path.unlink()
                        raise OSError("Range assembly mismatch, retry from byte zero")
                    raise ValueError("Archive content differs from pinned SHA-256")
                return
    raise ValueError("Too many redirects")


def arrays(path):
    with np.load(path, allow_pickle=False) as data:
        return dict(data)


def execute(store, job, temp):
    spec = json.loads(job["spec"])
    if (
        identity(spec) != job["id"]
        or spec["stage"] != job["stage"]
        or spec["revision"] != 1
    ):
        raise ValueError("Unsupported stage specification")
    cfg = spec["config"]
    paths = store.inputs(job)

    def save(data):
        with temp.open("wb") as f:
            np.savez(f, **data)
        if arrays(temp).keys() != data.keys():
            raise ValueError("Incomplete array output")

    def read(n):
        return json.loads(paths[n].read_text())

    match job["stage"]:
        case "download":
            # Keep a distinct partial per lease. A stale worker cannot append to
            # its successor's file. Only reuse attempts for this exact fingerprint.
            with store.db() as db:
                tokens = db.execute(
                    """SELECT owner FROM attempts WHERE job=? AND finished IS NOT NULL
                    ORDER BY started DESC""",
                    (job["id"],),
                ).fetchall()
            for (token,) in tokens:
                if not re.fullmatch("[0-9a-f]{32}", token):
                    continue
                old = store.objects / (token + ".part")
                if (
                    old.is_file()
                    and not old.is_symlink()
                    and old.stat().st_size <= MAX_BYTES
                ):
                    if not temp.exists():
                        shutil.copyfile(old, temp)
                    old.unlink(missing_ok=True)
            from .campaigns import job_budget

            budget = job_budget(store, job["id"])
            if budget:
                download(cfg, temp, store=store, budget=budget)
            else:
                download(cfg, temp)
        case "validate":
            temp.write_text(
                encode(science.validate(paths[0], spec["tic"], cfg["sector"]))
            )
        case "preprocess":
            curve = science.detrend(*science.raw(paths[0], cfg), config=cfg)
            curve["sector"] = np.full(len(curve["t"]), read(1)["SECTOR"], dtype=int)
            save(curve)
        case "combine":
            save(science.combine([arrays(p) for p in paths]))
        case "search":
            c = arrays(paths[0])
            save(science.search(c["t"], c["y"], c["e"], cfg))
        case "vet":
            temp.write_text(encode(science.vet(arrays(paths[0]), arrays(paths[1]))))
        case "compare":
            temp.write_text(
                encode(science.compare(read(0), cfg["reference"], cfg["limits"]))
            )
        case "sensitivity":
            from .followup import run_check

            temp.write_text(run_check(cfg, paths))
        case "diagnostics":
            temp.write_text(encode(diagnostics.diagnose(paths[1:], read(0), cfg)))
        case "report":
            from .report import bundle

            with store.db() as db:
                rows = db.execute(
                    """WITH RECURSIVE graph(id) AS (
                    SELECT parent FROM dependencies WHERE child=? UNION
                    SELECT d.parent FROM graph g JOIN dependencies d ON d.child=g.id)
                    SELECT j.id,j.spec,j.digest,a.environment,a.finished FROM graph JOIN jobs j USING(id)
                    JOIN attempts a ON a.job=j.id AND a.outcome='completed'
                    ORDER BY j.id,a.finished""",
                    (job["id"],),
                ).fetchall()
            stages = {}
            for key, recipe, digest, env, finished in rows:
                stages.setdefault(
                    key,
                    dict(
                        spec=json.loads(recipe),
                        sha256=digest,
                        environment=json.loads(env),
                        completed_utc_unix=finished,
                    ),
                )
            provenance = dict(
                report=job["id"],
                stages=stages,
                observations=[read(i) for i in range(3, len(paths))],
            )
            bundle(temp, read(0), arrays(paths[1]), arrays(paths[2]), provenance)
        case _:
            raise ValueError("Unknown stage")
