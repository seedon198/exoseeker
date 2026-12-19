"""Offline TLS replay on four exact, previously processed TESS return visits."""

import argparse
import fcntl
import json
import os
import platform
import sqlite3
from contextlib import closing
from importlib.metadata import version
from pathlib import Path

import numpy as np

from exoseeker import science
from experiments.tls import benchmark as tls

# BLS report IDs, combined NPZ and comparison digests from the completed controls.
VISITS = {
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
    (9054370, (29,)): (
        "b4cbbb391fa4cae1863f12034bee74c1631e0d389887824f12df1b10c2170bb8",
        "e5caedf9026bcbddb27b29fc43184a1efaa40e7a958d725a7933167c42bcab30",
        "2835f5b19cc4f2b14d029d83e11e5d4f0681c43828ff231f8d5a9c58dd726944",
    ),
}
PINS = {
    tls.MANIFEST: "8610d25ea605081195e1b5038ae679fa50f21605950dbdab8c1d3b80692d5682",
    tls.MANIFEST.with_name(
        "returns.json"
    ): "b6f38d060622eb350795d48e60fd5fb127d6b105c99c92ea465a9ae4205bc5c5",
    Path(
        science.__file__
    ): "1605a0a5a7888f0da8c1a5135a30d6b7fdb5825afc71857c8f411ca52c35c8cf",
    Path(
        tls.__file__
    ): "a31102939a335e79b4c9618a24a2e2486107ed0c3c6b50f8bd7874ffe6ad14cb",
    Path(__file__).with_name(
        "uv.lock"
    ): "0347ba57e69da498c823f5d0c809c9441d8453e4a0a52dd5f44706e908aca347",
}
THREADS = (
    "VECLIB_MAXIMUM_THREADS",
    "OMP_NUM_THREADS",
    "NUMBA_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
)


def load_case(root, tic, sectors):
    if (tic, sectors) not in VISITS:
        raise ValueError("Outside frozen return visits")
    if any(tls.digest(p) != h for p, h in PINS.items()):
        raise ValueError("Changed TLS inputs or method")
    if (root / "state.sqlite-wal").exists():
        raise ValueError("Use a quiescent private store or snapshot")
    run, curve_hash, comparison_hash = VISITS[tic, sectors]
    ref = json.loads(tls.MANIFEST.read_bytes())[str(tic)]["reference"]
    returns = tls.MANIFEST.with_name("returns.json")
    products = json.loads(returns.read_bytes())
    inputs = []
    for sector in sectors:
        (item,) = [p for p in products if p["tic"] == tic and p["sector"] == sector]
        key = item["sha256"]
        science.validate(tls.checked(root / "objects", key), tic, sector)
        inputs.append(dict(name=item["product"], sector=sector, sha256=key))
    with closing(
        sqlite3.connect(
            (root / "state.sqlite").resolve().as_uri() + "?immutable=1", uri=True
        )
    ) as db:
        row = db.execute(
            """SELECT r.manifest,c.digest,b.digest FROM runs r
            JOIN jobs j ON j.id=r.id AND j.stage='report' AND j.state='completed'
            JOIN dependencies cd ON cd.child=r.id AND cd.position=1
            JOIN jobs c ON c.id=cd.parent AND c.stage='combine' AND c.state='completed'
            JOIN dependencies bd ON bd.child=r.id AND bd.position=0
            JOIN jobs b ON b.id=bd.parent AND b.stage='compare' AND b.state='completed'
            WHERE r.id=? AND j.tic=?""",
            (run, tic),
        ).fetchone()
    if not row or row[1:] != (curve_hash, comparison_hash):
        raise ValueError("Missing or changed BLS control")
    manifest = json.loads(row[0])
    if (
        manifest["sample"] != "development"
        or manifest["tic"] != tic
        or manifest["reference"] != ref
        or [{k: p[k] for k in inputs[0]} for p in manifest["products"]] != inputs
    ):
        raise ValueError("Incorrect BLS inputs")
    with np.load(tls.checked(root / "objects", curve_hash), allow_pickle=False) as data:
        if tuple(np.unique(data["sector"])) != sectors:
            raise ValueError("Unexpected sectors")
        curve = tuple(data[k] for k in ("t", "y", "e"))
    baseline = json.loads(tls.checked(root / "objects", comparison_hash).read_bytes())
    if (
        baseline["sample"] != "development control"
        or baseline["reference"] != ref
        or baseline["signal"]["points"] != len(curve[0])
    ):
        raise ValueError("Unexpected BLS comparison")
    case = dict(
        schema=tls.SCHEMA,
        sample="development control",
        run_id=run,
        tic=tic,
        sectors=list(sectors),
        inputs=inputs,
        reference=ref,
    )
    return case, curve, baseline["signal"]


def metadata(tic, sectors):
    versions = {
        p: version(p)
        for p in (
            "transitleastsquares",
            "numba",
            "llvmlite",
            "numpy",
            "scipy",
            "astropy",
        )
    }
    if versions["transitleastsquares"] != "2.3.0" or any(
        os.getenv(k) != "1" for k in THREADS
    ):
        raise RuntimeError("Use the locked one-thread TLS environment")
    _, curve, comparison = VISITS[tic, sectors]
    return dict(
        algorithm="Transit Least Squares",
        config=tls.OPTIONS,
        period_search_order="ascending",
        curve_sha256=curve,
        bls_comparison_sha256=comparison,
        code_sha256=tls.digest(Path(__file__)),
        benchmark_sha256=PINS[Path(tls.__file__)],
        science_sha256=PINS[Path(science.__file__)],
        lock_sha256=PINS[Path(__file__).with_name("uv.lock")],
        manifest_sha256=PINS[tls.MANIFEST],
        returns_sha256=PINS[tls.MANIFEST.with_name("returns.json")],
        versions=versions,
        python=platform.python_version(),
        platform=platform.platform(),
        reference_tolerances=science.CHECK,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args()
    out = tls.ROOT / "results/returns_tls"
    if out.resolve() != out or out.is_relative_to(args.root.resolve()):
        raise ValueError("Unsafe result path")
    out.mkdir(parents=True, exist_ok=True)
    with (out / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for tic, sectors in VISITS:
            case, curve, baseline = load_case(args.root, tic, sectors)
            meta = metadata(tic, sectors)
            path = tls.previous(out, case, meta)
            if path:
                print("cached", path.name, flush=True)
                continue
            result = tls.measure(case, meta, curve, baseline)
            print(
                tls.publish(out, result).name,
                result["signal"],
                result["elapsed_s"],
                flush=True,
            )


if __name__ == "__main__":
    main()
