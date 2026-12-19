"""Archive completed, predeclared studies separately from signal or review records."""

import hashlib
import json
import os
import re
import shutil
import time
import zipfile
from pathlib import Path
from tempfile import NamedTemporaryFile

from .store import encode, identity, sha, sync_dir

PILOT = "19e59213b8b438d804ca07954041836706f25c684914ee5148164a5b8a951884"
PINS = "49eb1f217306aaecefacd1730c4f52cd2f9f4e5dd9c8afd14429056e66e1526f"
PAIRED = "676b69c4480183fc3d68d76dd164d5523ce0be155668ecd82d64563329166cfa"
SYSTEM_PINS = json.loads(Path(__file__).with_name("system_pins.json").read_text())
REPORT = {
    "paired": "summary.json",
    "pilot": "report.json",
    "multi": "report.json",
    "single": "report.json",
    "prospective": "report.json",
}


def read(path, pin=None, cap=2**20):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= cap:
        raise ValueError(f"Expected bounded regular file {path.name}")
    raw = path.read_bytes()
    if len(raw) > cap or (pin is not None and hashlib.sha256(raw).hexdigest() != pin):
        raise ValueError(f"Checksum or length mismatch for {path.name}")
    return raw


def paired(folder, config, store):
    raw = read(folder / "summary.json", cap=131072)
    summary = json.loads(raw)
    tag = summary.pop("sha256")
    recipe = summary["recipe"]
    if (
        identity(summary) != tag
        or summary["schema"] != "exoseeker.paired.v1"
        or summary["label"] != "Synthetic injections · development only"
        or not re.fullmatch(r"[0-9a-f]{64}", recipe)
        or summary["total"] != 100
        or summary["completed"] != 100
        or summary["injections"] != 80
        or summary["controls"] != 20
        or len(summary["checkpoints"]) != 100
        or len(set(summary["checkpoints"])) != 100
    ):
        raise ValueError("Incomplete or altered paired study")
    sub = folder / recipe
    if sub.is_symlink():
        raise ValueError("Unexpected recipe symlink")
    inputs = read(sub / "recipe.json", recipe)
    cfg = read(config / "paired_trials.json", PAIRED)
    plan = json.loads(inputs)
    if plan["config"] != json.loads(cfg):
        raise ValueError("Paired study configuration differs")
    files = {
        "summary.json": raw,
        "config/paired_trials.json": cfg,
        recipe + "/recipe.json": inputs,
    }
    for row in plan["inputs"]:
        digest = row["sha256"]
        if digest not in plan["config"]["products"][str(row["TICID"])]:
            raise ValueError("Unexpected source")
        files["inputs/" + digest] = read(store.artifact(digest), digest, 4_000_000)
    if len(files) != 6:
        raise ValueError("Expected three paired study input products")
    rows = []
    for i, digest in enumerate(summary["checkpoints"]):
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("Bad checkpoint name")
        raw = read(sub / (digest + ".json"), digest, 131072)
        item = json.loads(raw)
        if (
            item["recipe"] != recipe
            or item["index"] != i
            or item["label"] != summary["label"]
        ):
            raise ValueError("Wrong paired trial")
        rows.append(item["data"])
        files[recipe + "/" + digest + ".json"] = raw
    if identity(rows) != summary["results_sha256"]:
        raise ValueError("Trial sequence mismatch")
    controls = [r for r in rows if r["case"]["kind"] != "injection"]
    injected = [r for r in rows if r["case"]["kind"] == "injection"]
    if len(controls) != 20 or len(injected) != 80 or len(summary["cells"]) != 8:
        raise ValueError("Invalid trial mix")
    for arm in ("masked", "subtracted"):
        if (
            sum(x[arm]["recovered"] for x in injected) != summary[arm]
            or sum(x[arm]["trigger"] for x in controls) != summary["triggers"][arm]
        ):
            raise ValueError("Summary disagrees with paired measurements")
        for cell in summary["cells"]:
            group = [
                x
                for x in injected
                if x["case"]["period"] == cell["period"]
                and x["case"]["radius_ratio"] == cell["radius_ratio"]
            ]
            if (
                len(group) != cell["n"]
                or len(group) != 10
                or sum(x[arm]["recovered"] for x in group) != cell[arm]
            ):
                raise ValueError("Invalid recovery map")
    return files


def pilot(folder, config):
    protocol = read(config / "pilot.json", PILOT)
    pins = read(config / "pilot_pins.json", PINS)
    plan = json.loads(protocol)
    tag = read(folder / "report.sha256", cap=128)
    raw = read(folder / "report.json", tag.decode().strip())
    summary = json.loads(raw)
    expected = {r["tic"]: r for r in plan["cases"]}
    if (
        summary["schema"] != "exoseeker.pilot.v1"
        or summary["sample"] != "held-out pilot"
        or summary["protocol_sha256"] != PILOT
        or summary["pins_sha256"] != PINS
        or len(summary["cases"]) != 12
        or {r["tic"] for r in summary["cases"]} != set(expected)
    ):
        raise ValueError("Wrong held-out population")
    files = {
        "report.json": raw,
        "report.sha256": tag,
        "config/pilot.json": protocol,
        "config/pilot_pins.json": pins,
    }
    for row in summary["cases"]:
        case = expected[row["tic"]]
        if any(row[k] != case[k] for k in ["sector", "kind", "name"]):
            raise ValueError("Wrong pilot identity")
        product = case["product"]
        files[product] = read(folder / product, json.loads(pins)[product], 4_000_000)
        name = f"result-{row['tic']}.json"
        files[name] = read(folder / name, row["measurement_sha256"])
        result = json.loads(files[name])
        if (
            result.pop("sha256") != identity(result)
            or result["tic"] != row["tic"]
            or result["product_sha256"] != json.loads(pins)[product]
            or result["product"] != product
            or row["product"] != product
            or row["product_sha256"] != result["product_sha256"]
            or result["recipe"]["protocol_sha256"] != PILOT
            or result["recipe"]["pins_sha256"] != PINS
            or result["signal"]["period_d"] != row["period_d"]
            or result["signal"]["flags"] != row["flags"]
        ):
            raise ValueError("Pilot measurement mismatch")
    for name, meta in plan["catalogs"].items():
        files[name] = read(folder / name, meta["sha256"], 4_000_000)
    return files


def pinned_control(study, folder, config):
    """Collect only the explicitly reviewed studies, including their original inputs."""
    data = {}
    for name, digest in SYSTEM_PINS[study].items():
        if not re.fullmatch(r"(?:config/)?[A-Za-z0-9_.-]+", name) or ".." in name:
            raise ValueError("Bad control file name")
        base = config if name.startswith("config/") else folder
        data[name] = read(base / Path(name).name, digest, 4_000_000)
    if study == "single":
        # Preserve blind measurement and post-hoc comparison as independent files.
        combined = {
            "reference": json.loads(data["config/single_reference.json"]),
            "config": json.loads(data["config/single.json"]),
        }
        for section in ("blind", "score"):
            (raw,) = [
                raw for name, raw in data.items() if name.startswith(section + "-")
            ]
            combined[section] = json.loads(raw)
        data["report.json"] = encode(combined).encode()
    return data


def study_plot(store, key):
    with store.db() as db:
        files, _ = validate_record(db, key)
    for item in files:
        name = item["name"]
        if name.endswith(".png") and any(
            pins.get(name) == item["digest"] for pins in SYSTEM_PINS.values()
        ):
            return read(store.artifact(item["digest"]), item["digest"])
    raise KeyError("No archived control plot")


def attach(store, study, folder, config):
    folder, config = Path(folder), Path(config)
    if study not in REPORT or folder.is_symlink() or config.is_symlink():
        raise ValueError("Invalid study location")
    if study in SYSTEM_PINS:
        data = pinned_control(study, folder, config)
    else:
        data = (
            paired(folder, config, store)
            if study == "paired"
            else pilot(folder, config)
        )
    files = [
        dict(name=k, digest=hashlib.sha256(v).hexdigest(), bytes=len(v))
        for k, v in sorted(data.items())
    ]
    if shutil.disk_usage(store.root).free < 2**30 + sum(x["bytes"] for x in files):
        raise OSError("Disk reserve")
    for f in files:
        path = store.artifact(f["digest"])
        if not path.exists():
            with NamedTemporaryFile(dir=store.objects) as tmp:
                tmp.write(data[f["name"]])
                tmp.flush()
                os.fsync(tmp.fileno())
                try:
                    os.link(tmp.name, path)
                except FileExistsError:
                    pass
        if path.is_symlink() or sha(path) != f["digest"]:
            raise ValueError("Damaged validation object")
    sync_dir(store.objects)
    manifest = dict(study=study, files=files)
    key = identity(manifest)
    now = time.time()
    with store.db(True) as db:
        if db.execute(
            "INSERT OR IGNORE INTO validation_records VALUES (?,?,?,?,?)",
            (key, study, now, encode(manifest), data[REPORT[study]].decode()),
        ).rowcount:
            db.executemany(
                "INSERT INTO validation_files VALUES (?,?,?,?)",
                [(key, f["name"], f["digest"], f["bytes"]) for f in files],
            )
            db.execute(
                "INSERT INTO events(time,action,detail) VALUES(?,?,?)",
                (now, "validation study archived", study + " " + key),
            )
    return dict(id=key, study=study, files=len(files))


def validate_record(db, key):
    row = db.execute(
        "SELECT study,manifest,report FROM validation_records WHERE id=?", (key,)
    ).fetchone()
    if row is None:
        raise KeyError("Unknown validation record")
    study, meta, report = row
    manifest = json.loads(meta)
    files = [
        dict(name=n, digest=h, bytes=b)
        for n, h, b in db.execute(
            "SELECT name,digest,bytes FROM validation_files WHERE record=? ORDER BY name",
            (key,),
        )
    ]
    tag = hashlib.sha256(report.encode()).hexdigest()
    if (
        identity(manifest) != key
        or manifest != dict(study=study, files=files)
        or not any(f["name"] == REPORT[study] and f["digest"] == tag for f in files)
        or (
            study == "prospective"
            and {f["name"]: f["digest"] for f in files} != SYSTEM_PINS[study]
        )
    ):
        raise ValueError("Invalid study manifest")
    return files, json.loads(report)


def latest(db):
    out = {}
    for study in REPORT:
        row = db.execute(
            "SELECT id,imported FROM validation_records WHERE study=? ORDER BY imported DESC LIMIT 1",
            (study,),
        ).fetchone()
        if row:
            try:
                files, report = validate_record(db, row[0])
                report.pop("checkpoints", None)
                out[study] = dict(
                    id=row[0],
                    imported=row[1],
                    size=sum(f["bytes"] for f in files),
                    report=report,
                )
            except (KeyError, ValueError):
                out[study] = dict(error="Archived study failed integrity verification")
    return out


def write_zip(store, key, stream):
    with store.db() as db:
        files, _ = validate_record(db, key)
    with zipfile.ZipFile(stream, "w") as z:
        for f in files:
            name = f["name"]
            if (
                not re.fullmatch(r"(?:[A-Za-z0-9_-]+/)?[A-Za-z0-9_.-]+", name)
                or ".." in name
            ):
                raise ValueError("Untrusted archive filename")
            payload = read(store.artifact(f["digest"]), f["digest"], 4_000_000)
            z.writestr(
                zipfile.ZipInfo(name), payload, compress_type=zipfile.ZIP_DEFLATED
            )
        z.writestr(zipfile.ZipInfo("manifest.json"), encode(dict(id=key, files=files)))
