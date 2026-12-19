"""Offline verification and post hoc checks. Does not modify results or classifications."""

import json
import math

from astropy.coordinates import SkyCoord
from astropy.io import fits

from exoseeker.store import sha
from experiments.pilot import fetch
from experiments.pilot import run as pilot

from . import methods
from .acquire import CAL_PINS, CUTOFF, cohort, design
from .selection import FOLDER, PINS, select

ORIGINAL = {
    "report.json": "7d322b8fc40bda62c8f30c2fb60115eff7502a5534d06df624d9f6c4dd13415f",
    "calibration.json": "a08601fca05a8982a81d4691a79f08a076dcd938e2ecc6a62e2b5374f94913a1",
}
PIN_HASHES = {
    CAL_PINS: "69d97ab9e381062f547d8723213246a408fe34df3e0ba46c748282028448d8ce",
    PINS: "bfd80eee9439567b025a2b202502c25f2e0660c485d57eb8ce37d5305966a8e4",
    CUTOFF: "48daa7bb7a7360bea577c45f1baa67cf88bae33e851d974b7b4efb674f6952d8",
}


def posthoc(ref, signal, header):
    """Unscored timing cross-check and approximate coordinate offsets."""
    target = SkyCoord(header["RA_OBJ"], header["DEC_OBJ"], unit="deg")
    external = SkyCoord(ref["ra"], ref["dec"], unit="deg")
    dx, dy = target.spherical_offsets_to(external)
    out = dict(
        tic=ref["tic"],
        name=ref["name"],
        separation_arcsec=float(target.separation(external).arcsec),
    )
    if ref["kind"] == "EB":
        toi = ref["toi"]
        p = float(toi["pl_orbper"])
        t0 = float(toi["pl_tranmid"]) - 2457000
        events = signal["sampled_events"]
        out.update(
            toi_residuals_min=[
                math.remainder(events[i]["btjd"] - t0, p) * 1440 for i in (0, -1)
            ]
            if events
            else []
        )
    else:
        # Test whether a 15.5-year difference in nominal coordinate epoch
        # accounts for most of the offset. No claim of astrometric precision.
        out.update(
            projected_residual_arcsec=math.hypot(
                dx.arcsec - header["PMRA"] * 0.0155,
                dy.arcsec - header["PMDEC"] * 0.0155,
            )
        )
    return out


def original(folder=FOLDER):
    cfg, _ = design()
    for path, digest in PIN_HASHES.items():
        if sha(path) != digest:
            raise ValueError(f"Changed freeze {path.name}")
    if select(folder) != cfg:
        raise ValueError("Changed source snapshots")
    diagnostics = []
    size = 0
    for filename, expected in ORIGINAL.items():
        if sha(folder / filename) != expected:
            raise ValueError(f"Changed {filename}")
        report = json.loads((folder / filename).read_bytes())
        pins = json.loads(
            (PINS if filename == "report.json" else CAL_PINS).read_bytes()
        )
        for ref, row in zip(cohort(report["cohort"]), report["cases"], strict=True):
            path = folder / ref["product"]
            pin = fetch.check(path, ref, pins[path.name])
            size += path.stat().st_size
            result = folder / f"result-{ref['tic']}.json"
            record = pilot.verify_record(
                result,
                dict(
                    tic=ref["tic"],
                    sector=ref["sector"],
                    product=path.name,
                    product_sha256=pin,
                ),
            )
            calculated = methods.apply(
                methods.describe(ref, record, cfg), report["cutoff"]
            )
            if (
                calculated | dict(measurement_sha256=sha(result), product=path.name)
                != row
            ):
                raise ValueError("Changed measurement or scoring")
            diagnostics.append(posthoc(ref, record["signal"], fits.getheader(path)))
    if size > cfg["max_fits_bytes"]:
        raise ValueError("FITS budget exceeded")
    return dict(fits_bytes=size, posthoc=diagnostics)


if __name__ == "__main__":
    print(json.dumps(original(), indent=2))
