"""One offline, alternate median-window BLS pass on pinned control photometry."""

import json
import platform
from importlib.metadata import version
from pathlib import Path

from . import pipeline, science
from .store import encode, sha

SCHEMA = "exoseeker.sensitivity.v1"
PREP = science.PREP | {"window_d": 1.25}
MAX_BYTES = 512_000


def _inputs(manifest, paths):
    if not isinstance(manifest, dict) or manifest.get("sample") != "development":
        raise ValueError("Expected a development run")
    tic = manifest.get("tic")
    if type(tic) is not int or str(tic) not in pipeline.CONTROLS:
        raise ValueError("Unknown control")
    if manifest.get("reference") != pipeline.CONTROLS[str(tic)]["reference"]:
        raise ValueError("Unexpected control reference")
    products = manifest.get("products")
    if (
        not isinstance(products, list)
        or not 1 <= len(products) <= 2
        or not isinstance(paths, (list, tuple))
        or len(paths) != len(products)
    ):
        raise ValueError("Supply one or two ordered control observations")
    pins = pipeline.pins(tic)
    inputs = []
    for product in products:
        if not isinstance(product, dict):
            raise ValueError("Invalid product descriptor")
        name, sector = product.get("name"), product.get("sector")
        if (
            not isinstance(name, str)
            or name not in pins
            or product.get("sha256") != pins[name]
            or type(sector) is not int
            or sector != int(name.split("-")[1][1:])
            or (inputs and sector != inputs[-1]["sector"] + 1)
        ):
            raise ValueError("Expected consecutive pinned sectors for this TIC")
        inputs.append(dict(name=name, sector=sector, sha256=pins[name]))
    return tic, inputs


def analyze(manifest, paths):
    """Return a bounded comparison with no database, network or output writes."""
    tic, inputs = _inputs(manifest, paths)
    parts = []
    for item, path in zip(inputs, paths, strict=True):
        if (
            not isinstance(path, Path)
            or path.is_symlink()
            or not path.is_file()
            or not 0 < path.stat().st_size <= pipeline.MAX_BYTES
            or sha(path) != item["sha256"]
        ):
            raise ValueError("Invalid or changed sensitivity input")
        science.validate(path, tic, item["sector"])
        raw = science.raw(path, PREP)
        if sha(path) != item["sha256"]:
            raise ValueError("Observation changed while reading")
        parts.append(science.detrend(*raw, config=PREP))
    curve = science.combine(parts)
    peak = science.search(curve["t"], curve["y"], curve["e"], science.GRID)
    result = science.compare(
        science.vet(curve, peak),
        pipeline.CONTROLS[str(tic)]["reference"],
        science.CHECK,
    )
    result.update(
        schema=SCHEMA,
        provenance=dict(
            method="sample_median",
            preprocessing=PREP,
            grid=science.GRID,
            limits=science.CHECK,
            tic=tic,
            inputs=inputs,
            science_sha256=sha(Path(science.__file__)),
            code_sha256=sha(Path(__file__)),
            versions=dict(
                python=platform.python_version(),
                **{key: version(key) for key in ("numpy", "scipy", "astropy")},
            ),
        ),
        limitations=[
            "Same observations as the original control. No independent confirmation.",
            "A sample median can attenuate real signals. Gaps alter its effective span.",
            "Strongest BLS peak only. Formal errors omit trend uncertainty and correlated noise.",
        ],
    )
    # Reject non-finite values and detach nested mutable settings from the result.
    raw_json = encode(result).encode()
    if len(raw_json) > MAX_BYTES:
        raise ValueError("Sensitivity result exceeds the evidence size limit")
    return json.loads(raw_json)
