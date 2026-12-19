"""Offline BATMAN fits for three pinned later visits. Requires a quiescent snapshot."""

import argparse
import json
import os
import platform
import sqlite3
from contextlib import closing
from importlib.metadata import version
from pathlib import Path

import numpy as np

from exoseeker import science
from experiments import physical_fit as model
from experiments.pilot.fetch import publish

OUTPUT = model.ROOT / "results/returns_fit"
RETURNS = model.MANIFEST.with_name("returns.json")
PINS = {
    model.MANIFEST: "8610d25ea605081195e1b5038ae679fa50f21605950dbdab8c1d3b80692d5682",
    RETURNS: "b6f38d060622eb350795d48e60fd5fb127d6b105c99c92ea465a9ae4205bc5c5",
    Path(
        model.__file__
    ): "66a4c5800196bccdb85d4da82461d533a363a1cff5ff2a0ef938553ffcb54807",
    Path(
        science.__file__
    ): "1605a0a5a7888f0da8c1a5135a30d6b7fdb5825afc71857c8f411ca52c35c8cf",
    model.ROOT
    / "uv.lock": "3e6ad3dce1d99d1727845cebe85582a4a9af04c68850869868f770b05ca1d81c",
}
# Exact report job, combined light curve and comparison object identities.
CASES = {
    (100100827, (29,)): (
        "72af6f67ab2bb61ca3f91238d6c93ab3094950a843cf8608e896a19844f9a118",
        "5c1d6a0bbfc799c34ade4aacff16a462862ac7cfb1235a2c5c4bd9b894d72918",
        "85111660cd3e7d4d982354da03237ee24c2f592b206bbb979556abef003db572",
    ),
    (100100827, (29, 30)): (
        "cee727c646a34e2b05fd743782372c3dc574ac205e6d80e4c4f53062a5ae06c8",
        "f4f3860ac293b2d93d6f41b18fabf70f204c922190191388d61a530bed566560",
        "a8eb65ac8d29774cae11d241a94f9b39518f08ad431de3159bed577ff0efd7ba",
    ),
    (402026209, (28,)): (
        "f9d34e3019929409eeb93b001fb80825ab3a5a1fcfbd40b8ce680fb04bcd8717",
        "960aba34bb339806afb6949ecab7a28dfada6e050542becd2953e36710b1b814",
        "a35a80477c4f8f0eaf5a89c0caabb6f777ae7ffc8b0a580e7091eae139371f64",
    ),
}


def filename(tic, sectors):
    return str(tic) + "".join(f"-s{s}" for s in sectors) + ".json"


def snapshot(root):
    """Refuse outstanding WAL content. No journal side effects on the original copy."""
    dbfile = root / "state.sqlite"
    wal = root / "state.sqlite-wal"
    if (
        not dbfile.is_file()
        or dbfile.is_symlink()
        or (wal.exists() and wal.stat().st_size)
    ):
        raise ValueError("Supply a closed checkpointed snapshot")
    return sqlite3.connect(dbfile.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)


def load(root, tic, sectors):
    run, combined, comparison = CASES[tic, sectors]
    for path, digest in PINS.items():
        if model.digest(path) != digest:
            raise ValueError(f"Changed input {path.name}")
    reference = json.loads(model.MANIFEST.read_bytes())[str(tic)]["reference"]
    with closing(snapshot(root)) as db:
        row = db.execute(
            """SELECT r.manifest,c.digest,b.digest,s.spec FROM runs r
             JOIN jobs j ON j.id=r.id
             JOIN dependencies d ON d.child=j.id AND d.position=1
             JOIN jobs c ON c.id=d.parent AND c.stage='combine' AND c.state='completed'
             JOIN dependencies a ON a.child=j.id AND a.position=0
             JOIN jobs b ON b.id=a.parent AND b.stage='compare' AND b.state='completed'
             JOIN dependencies f ON f.child=j.id AND f.position=2
             JOIN jobs s ON s.id=f.parent AND s.stage='search' AND s.state='completed'
             WHERE r.id=? AND j.tic=? AND j.stage='report' AND j.state='completed'""",
            (run, tic),
        ).fetchone()
    if (
        row is None
        or row[1:3] != (combined, comparison)
        or json.loads(row[3])["config"] != science.GRID
    ):
        raise ValueError("Missing or changed BLS run")
    manifest = json.loads(row[0])
    pinned = json.loads(RETURNS.read_bytes())
    inputs = []
    cadences = set()
    for sector in sectors:
        (product,) = [p for p in pinned if (p["tic"], p["sector"]) == (tic, sector)]
        raw = model.verified(root, product["sha256"])
        cadences.add(science.validate(raw, tic, sector)["TIMEDEL"])
        inputs.append(
            dict(name=product["product"], sector=sector, sha256=product["sha256"])
        )
    actual = [
        {key: r[key] for key in ("name", "sector", "sha256")}
        for r in manifest["products"]
    ]
    if (
        actual != inputs
        or manifest["tic"] != tic
        or manifest["sample"] != "development"
        or reference != manifest["reference"]
        or len(cadences) != 1
    ):
        raise ValueError("Run manifest or cadence mismatch")
    with np.load(model.verified(root, combined), allow_pickle=False) as saved:
        curve = dict(saved)
    baseline = json.loads(model.verified(root, comparison).read_bytes())
    if (
        baseline["sample"] != "development control"
        or baseline["reference"] != reference
        or sorted(set(curve["sector"])) != list(sectors)
        or baseline["outcome"] != "known planet control recovered"
    ):
        raise ValueError("Unexpected BLS comparison")
    provenance = dict(
        algorithm="BATMAN",
        config=model.CONFIG,
        curve_sha256=combined,
        bls_comparison_sha256=comparison,
        cadence_d=cadences.pop(),
        code_sha256=PINS[Path(model.__file__)],
        loader_sha256=model.digest(Path(__file__)),
        lock_sha256=PINS[model.ROOT / "uv.lock"],
        science_sha256=PINS[Path(science.__file__)],
        manifest_sha256=PINS[model.MANIFEST],
        returns_sha256=PINS[RETURNS],
        python=platform.python_version(),
        versions={
            k: version(k) for k in ("batman-package", "numpy", "scipy", "astropy")
        },
    )
    case = dict(
        schema="exoseeker.fit.v1",
        sample="development control",
        tic=tic,
        sectors=list(sectors),
        inputs=inputs,
        run_id=run,
        provenance=provenance,
        reference=reference,
    )
    return case, curve, baseline["signal"]


def run(root, folder=OUTPUT):
    if root.resolve() in [folder.resolve(), *folder.resolve().parents]:
        raise ValueError("Keep fit evidence separate from input")
    folder.mkdir(parents=True, exist_ok=True)
    for tic, sectors in CASES:
        case, curve, bls = load(root, tic, sectors)
        path = folder / filename(tic, sectors)
        if path.exists():
            if path.is_symlink() or path.stat().st_size > 2**20:
                raise ValueError("Unsafe fit path")
            old = json.loads(path.read_bytes())
            if old.pop("content_sha256", None) != model.content_digest(old) or any(
                old.get(k) != v for k, v in case.items()
            ):
                raise ValueError("Changed cached fit")
            print("verified", path, flush=True)
            continue
        report = model.fit(case, curve, bls)
        report["content_sha256"] = model.content_digest(report)
        publish(path, json.dumps(report, sort_keys=True, allow_nan=False).encode())
        print(path, report["signal"], report["elapsed_s"], flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--root",
        type=Path,
        required=True,
        help="Closed scratch copy of completed validation store",
    )
    run(parser.parse_args().root)
