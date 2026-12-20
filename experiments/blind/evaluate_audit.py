"""Read-only chain from the original study digests to records, controls and labels."""

import argparse
import json
from pathlib import Path

from exoseeker.store import identity, sha
from experiments.pilot import fetch
from experiments.pilot import run as pilot

from . import cohort, evaluate, inputs, score

ORIGINAL = {
    "calibration.json": "eaf1ac1b32743ec47334a262fca6c20206314de1dabb01716b496f07ad7a474d",
    "report.json": "ea3fc6cc84addb647f9bd99932c393c74f4800830be046cdbf75d44aaee111ee",
}
PIN_HASHES = {
    inputs.CAL_PINS: "9efaa16d578e34ba259d46beca9742688bb77a944c751008b2acbb06114ba94e",
    inputs.PINS: "c32fcd583772da455b0b3ec79b7e02dac57666101308fa29977003b76ddf58b1",
    evaluate.CUTOFF: "522761ebfc9fac77159a976b98e286644e661d751a9d266245aff873f2bed0f7",
}


def checked_json(path, expected):
    if path.is_symlink() or not path.is_file() or sha(path) != expected:
        raise ValueError(f"Changed or missing {path.name}")
    return json.loads(path.read_bytes())


def verify(folder=inputs.FOLDER):
    folder = Path(folder)
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Expected the original validation study folder")
    cfg, _ = inputs.design()
    labels = [n for src in cfg["catalogs"] for n in (src, src + ".url")]
    for name in [*labels, "visits.json", "visits-query.json"]:
        if (folder / name).is_symlink() or not (folder / name).is_file():
            raise ValueError(f"Missing or unsafe metadata {name}")
    if cohort.select(folder) != cfg:
        raise ValueError("Changed selection inputs")
    pinned = {p: checked_json(p, digest) for p, digest in PIN_HASHES.items()}
    size = count = 0
    for role, filename, pin_path in (
        ("calibration", "calibration.json", inputs.CAL_PINS),
        ("evaluation", "report.json", inputs.PINS),
    ):
        report = checked_json(folder / filename, ORIGINAL[filename])
        # Preserve the original platform and version fields on a different reader.
        current = evaluate.recipe(role, pin_path)
        source = {key: report[key] for key in current}
        if any(
            source[key] != val
            for key, val in current.items()
            if key.endswith("_sha256")
        ):
            raise ValueError("Original measurement code or inputs changed")
        pins = pinned[pin_path]
        cases = inputs.cohort(role)
        if set(pins) != {ref["product"] for ref in cases}:
            raise ValueError("Unexpected products")
        rows = []
        for ref, item in zip(cases, report["cases"], strict=True):
            path = folder / ref["product"]
            pin = fetch.check(path, ref, pins[path.name])
            size += path.stat().st_size
            count += 1
            if (
                path.stat().st_size > cfg["max_per_product"]
                or size > cfg["max_fits_bytes"]
            ):
                raise ValueError("Transfer budget exceeded")
            result = folder / f"result-{ref['tic']}.json"
            data = pilot.verify_record(
                result,
                dict(
                    tic=ref["tic"],
                    sector=ref["sector"],
                    product=path.name,
                    product_sha256=pin,
                    recipe=source,
                    byte_count=path.stat().st_size,
                    source_url=fetch.location(ref),
                ),
            )
            digest = sha(result)
            if digest != item["measurement_sha256"]:
                raise ValueError("Changed original measurement")
            rows.append(
                score.describe(ref, data)
                | dict(
                    measurement_sha256=digest,
                    profile_sha256=identity({k: data[k] for k in ("signal", "shape")}),
                )
            )
        if role == "calibration":
            boundary = evaluate.frozen_boundary(report)
        elif (
            report["calibration_sha256"] != ORIGINAL["calibration.json"]
            or report["cutoff_sha256"] != PIN_HASHES[evaluate.CUTOFF]
        ):
            raise ValueError("Calibration dependency mismatch")
        calculated = score.compare(rows, boundary, evaluation=role == "evaluation")
        if any(report[key] != val for key, val in calculated.items()):
            raise ValueError("Original paired score disagrees")
    return dict(
        schema="exoseeker.primary_shape.audit.v1",
        fits_bytes=size,
        measurements=count,
        calibration_sha256=ORIGINAL["calibration.json"],
        report_sha256=ORIGINAL["report.json"],
        metrics=report["metrics"],
        checks=report["checks"],
        criterion_met=report["criterion_met"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=inputs.FOLDER)
    print(json.dumps(verify(parser.parse_args().folder), indent=2))
