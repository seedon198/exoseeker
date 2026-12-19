"""Mirror a verified prefix of the offline synthetic calibration into SQLite."""

import hashlib
import json
import os
import re
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from .store import encode, identity, sha, sync_dir

SCHEMA = "exoseeker.calibration.v1"
LABEL = "Synthetic calibration · development only"
FREEZE = 1998
INJECT = 3998
TOTAL = 4638
MAX_META = 131072
MAX_TRIAL = 32768
MAX_BYTES = 128 * 2**20
DESIGN = "64e5fe2349957ccb456fc5203446fbf3723160aebb000078fdfdf6d1d62fa7d9"
PAIRED = "a096a88e548c5bd8830b5d44a30f7f7951b4a4df9dfac14623e0d3b209768c15"
HOSTS = (100100827, 402026209)
ARMS = ("masked", "subtracted")
NAMES = {-4: "recipe.json", -3: "freeze.json", -2: "baseline.json", -1: "final.json"}
HEX = re.compile("[a-f0-9]{64}")
TRIAL = re.compile(r"([0-9]{4})-([a-f0-9]{64})\.json")


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _read(path, limit=MAX_META):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected regular calibration file {path.name}")
    with path.open("rb") as src:
        raw = src.read(limit + 1)
    if not 0 < len(raw) <= limit:
        raise ValueError(f"Unexpected size of {path.name}")
    return raw


def _json(raw, signed):
    data = json.loads(raw)
    if (
        not isinstance(data, dict)
        or encode(data).encode() != raw
        or data.get("schema") != SCHEMA
        or data.get("label") != LABEL
    ):
        raise ValueError("Invalid synthetic calibration record")
    if signed and identity(
        {k: v for k, v in data.items() if k != "sha256"}
    ) != data.get("sha256"):
        raise ValueError("Invalid calibration metadata checksum")
    return data


def _phase(i):
    if i < FREEZE:
        return "calibration"
    if i < INJECT:
        return "evaluation"
    return "injection" if i < TOTAL else "complete"


def _summary(raw):
    s = _json(raw, True)
    n = s.get("completed")
    if (
        type(n) is not int
        or not 0 <= n <= TOTAL
        or s.get("total") != TOTAL
        or not HEX.fullmatch(s.get("recipe", ""))
        or not HEX.fullmatch(s.get("prefix_sha256", ""))
    ):
        raise ValueError("Invalid calibration summary")
    frozen = s.get("freeze_sha256")
    baseline = s.get("baseline_sha256")
    if (
        (n >= FREEZE) != (frozen is not None)
        or (frozen is not None and not HEX.fullmatch(frozen))
        or (n > INJECT) != (baseline is not None)
        or (n >= FREEZE) != (s.get("thresholds") is not None)
        or s.get("stage") != _phase(n)
        or s.get("calibration") != min(n, FREEZE)
        or s.get("evaluation") != max(0, min(n, INJECT) - FREEZE)
        or s.get("injections") != max(0, n - INJECT)
        or (baseline is not None and not HEX.fullmatch(baseline))
    ):
        raise ValueError("Calibration dependency mismatch")
    return s


def _head(row):
    recipe, completed, digest, raw = row
    s = _summary(raw)
    if _hash(raw) != digest or recipe != s["recipe"] or completed != s["completed"]:
        raise ValueError("Calibration head mismatch")
    return s


def latest(db):
    """Return a verified head only. Never read the mutable experiment directory."""
    row = db.execute("""SELECT h.recipe,h.completed,h.digest,h.summary FROM calibration_heads h
        JOIN calibration_log l ON l.recipe=h.recipe AND l.completed=h.completed
        ORDER BY l.id DESC LIMIT 1""").fetchone()
    return _head(row) if row else None


def _slots(s):
    slots = {-4}
    if s["completed"] >= FREEZE:
        slots.add(-3)
    if s.get("baseline_sha256") is not None:
        slots.add(-2)
    if s["completed"] == TOTAL:
        slots.add(-1)
    return slots | set(range(s["completed"]))


def _prefix(hashes, n):
    h = hashlib.sha256()
    for i in range(n):
        h.update(bytes.fromhex(hashes[i]))
    return h.hexdigest()


def _check_file(s, slot, digest, raw, hashes):
    if _hash(raw) != digest:
        raise ValueError("Calibration file checksum mismatch")
    obj = _json(raw, slot in (-3, -2, -1))
    if slot == -4:
        if (
            digest != s["recipe"]
            or identity(obj["design"]) != DESIGN
            or identity(obj["config"]) != PAIRED
            or obj["sources"]["calibration/design.json"]
            != "c41b80bfbf23c1e6585e85972f96bc4bdf3ffb23f438216f01173bd38ad93623"
            or obj["sources"]["paired_trials.json"] != obj["design"]["parent_design"]
            or [(p["TICID"], p["sha256"]) for p in obj["inputs"]]
            != [
                (tic, pin)
                for tic in HOSTS
                for pin in obj["config"]["products"][str(tic)]
            ]
        ):
            raise ValueError("Wrong calibration recipe")
        return obj
    if obj.get("recipe") != s["recipe"]:
        raise ValueError("Calibration recipe mismatch")
    if slot >= 0:
        stage = _phase(slot)
        case = obj["data"]["case"]
        split, base = (
            (0, 0) if slot < FREEZE else (1, FREEZE) if slot < INJECT else (2, INJECT)
        )
        host = HOSTS[slot % 2]
        if (
            type(obj.get("index")) is not int
            or obj["index"] != slot
            or obj.get("stage") != stage
            or case["stage"] != stage
            or case["tic"] != host
            or case["seed"] != [2026121947, host, split, (slot - base) // 2]
            or obj.get("freeze_sha256")
            != (s["freeze_sha256"] if slot >= FREEZE else None)
            or obj.get("baseline_sha256")
            != (s["baseline_sha256"] if slot >= INJECT else None)
        ):
            raise ValueError("Invalid calibration trial dependencies")
    elif slot == -3:
        if (
            obj["sha256"] != s["freeze_sha256"]
            or obj["completed"] != FREEZE
            or obj["prefix_sha256"] != _prefix(hashes, FREEZE)
            or obj["thresholds"] != s["thresholds"]
        ):
            raise ValueError("Incorrect frozen thresholds")
    elif slot == -2:
        if (
            obj["sha256"] != s["baseline_sha256"]
            or obj["freeze_sha256"] != s["freeze_sha256"]
        ):
            raise ValueError("Incorrect baseline")
    elif (
        obj["prefix_sha256"] != s["prefix_sha256"]
        or obj["summary"] != s
        or obj["completed"] != TOTAL
        or obj["freeze_sha256"] != s["freeze_sha256"]
        or obj["baseline_sha256"] != s["baseline_sha256"]
    ):
        raise ValueError("Final calibration prefix mismatch")
    return obj


def _counts(previous=None):
    if previous:
        return {k: previous[k] for k in (*ARMS, "triggers", "updated")}
    return dict(masked=0, subtracted=0, triggers={arm: 0 for arm in ARMS}, updated=None)


def _add(counts, slot, data):
    if slot < 0:
        return
    counts["updated"] = data["completed"]
    if slot < FREEZE:
        return
    target, metric = (
        (counts["triggers"], "trigger") if slot < INJECT else (counts, "recovered")
    )
    for arm in ARMS:
        value = data["data"][arm][metric]
        if type(value) is not bool:
            raise ValueError("Invalid calibration outcome")
        target[arm] += int(value)


def _directory(path):
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError("Unsafe calibration directory")
    return path


def _paths(root, s):
    folder = _directory(root / s["recipe"])
    trial_dir = _directory(folder / "trials")
    return folder, trial_dir


def _trial_names(folder, first, stop):
    """Only consider files acknowledged by this snapshot of summary.json."""
    names = {}
    if first >= stop or not folder.exists():
        return names
    with os.scandir(folder) as entries:
        for entry in entries:
            m = TRIAL.fullmatch(entry.name)
            if not m:
                continue
            i = int(m[1])
            if first <= i < stop:
                if i in names:
                    raise ValueError("Conflicting trial files")
                names[i] = m[2]
    return names


def _path(paths, slot, digest):
    folder, trials = paths
    return folder / NAMES[slot] if slot < 0 else trials / f"{slot:04d}-{digest}.json"


def _stage(db, output, s):
    key, n = s["recipe"], s["completed"]
    row = db.execute(
        "SELECT * FROM calibration_heads WHERE recipe=?", (key,)
    ).fetchone()
    old = _head(row) if row else None
    first = old["completed"] if old else 0
    if old and first >= n:
        if old != s:
            raise ValueError("Refusing calibration rollback or conflicting summary")
        return None
    hashes = dict(
        db.execute("SELECT slot,digest FROM calibration_files WHERE recipe=?", (key,))
    )
    if old and (
        hashes.keys() != _slots(old) or _prefix(hashes, first) != old["prefix_sha256"]
    ):
        raise ValueError("Corrupted calibration prefix")
    paths = _paths(output, s)
    pending = _slots(s) - hashes.keys()
    hashes.update(_trial_names(paths[1], first, n))
    if (
        len(hashes.keys() & set(range(n))) != n
        or _prefix(hashes, n) != s["prefix_sha256"]
    ):
        raise ValueError("Calibration trial prefix missing or altered")
    staged = []
    counts = _counts(old)
    size = 0
    for slot in sorted(pending):
        raw = _read(
            _path(paths, slot, hashes.get(slot)), MAX_META if slot < 0 else MAX_TRIAL
        )
        size += len(raw)
        if size > MAX_BYTES:
            raise ValueError("Calibration batch exceeds limit")
        digest = hashes[slot] if slot >= 0 else _hash(raw)
        _add(counts, slot, _check_file(s, slot, digest, raw, hashes))
        staged.append((key, slot, digest, raw))
    if counts != _counts(s):
        raise ValueError("Calibration counters disagree with verified checkpoints")
    # Head-only edits must not replace or discard frozen dependencies.
    if old and any(
        old.get(k) is not None and old[k] != s.get(k)
        for k in ("freeze_sha256", "baseline_sha256", "thresholds")
    ):
        raise ValueError("Calibration changed frozen metadata")
    return row[2] if row else None, staged, size


def mirror(store, output):
    """Copy only newly acknowledged files. Publish the whole batch atomically."""
    output = _directory(Path(output))
    path = output / "summary.json"
    if not path.exists() and not path.is_symlink():
        return None
    raw = _read(path)
    s = _summary(raw)
    key, n, digest = s["recipe"], s["completed"], _hash(raw)
    with store.db() as db:
        db.execute("BEGIN")
        batch = _stage(db, output, s)
    if batch is None:
        return s
    previous, files, size = batch
    with store.db(True) as db:
        row = db.execute(
            "SELECT digest FROM calibration_heads WHERE recipe=?", (key,)
        ).fetchone()
        if row and row[0] == digest:
            return s
        if (row[0] if row else None) != previous:
            raise ValueError("Calibration mirror advanced concurrently")
        used = db.execute(
            "SELECT coalesce(sum(length(payload)),0) FROM calibration_files"
        ).fetchone()[0]
        if used + size > MAX_BYTES or (
            not row
            and db.execute("SELECT count(*) FROM calibration_heads").fetchone()[0] >= 4
        ):
            raise ValueError("Calibration mirror exceeds storage limit")
        db.execute(
            """INSERT INTO calibration_heads VALUES(?,?,?,?)
            ON CONFLICT(recipe) DO UPDATE SET completed=excluded.completed,
            digest=excluded.digest,summary=excluded.summary""",
            (key, n, digest, raw),
        )
        db.executemany("INSERT INTO calibration_files VALUES(?,?,?,?)", files)
        db.execute(
            """INSERT INTO calibration_log(recipe,completed,digest,prefix,imported)
                      VALUES(?,?,?,?,?)""",
            (key, n, digest, s["prefix_sha256"], time.time()),
        )
    return s


def _audit(db, s):
    recipe = s["recipe"]
    rows = dict(
        db.execute(
            "SELECT slot,digest FROM calibration_files WHERE recipe=?", (recipe,)
        )
    )
    if rows.keys() != _slots(s):
        raise ValueError("Missing or extra calibration files")
    prefix = hashlib.sha256()
    prefixes = [prefix.hexdigest()]
    for i in range(s["completed"]):
        prefix.update(bytes.fromhex(rows[i]))
        prefixes.append(prefix.hexdigest())
    if prefixes[-1] != s["prefix_sha256"]:
        raise ValueError("Calibration history prefix mismatch")
    last = -1
    for n, digest, observed in db.execute(
        "SELECT completed,digest,prefix FROM calibration_log WHERE recipe=? ORDER BY id",
        (recipe,),
    ):
        if n <= last or n >= len(prefixes) or observed != prefixes[n]:
            raise ValueError("Calibration progress audit mismatch")
        last = n
    if last != s["completed"] or digest != identity(s):
        raise ValueError("Missing latest calibration progress")
    counts = _counts()
    # Stream the canonical JSON array used for results_sha256. The prefix above
    # covers complete trial files, whereas this hash covers the data objects.
    results = hashlib.sha256(b"[") if s["completed"] == TOTAL else None
    report = None
    for slot, raw in db.execute(
        "SELECT slot,payload FROM calibration_files WHERE recipe=? ORDER BY slot",
        (recipe,),
    ):
        obj = _check_file(s, slot, rows[slot], raw, rows)
        _add(counts, slot, obj)
        if slot == -1:
            report = obj
        if slot >= 0 and results is not None:
            if slot:
                results.update(b",")
            results.update(encode(obj["data"]).encode())
    if counts != _counts(s):
        raise ValueError("Calibration summary counters changed")
    if results is not None:
        results.update(b"]")
        if results.hexdigest() != report.get("results_sha256"):
            raise ValueError("Calibration results checksum mismatch")
        analysis = report["analysis"]
        pooled = analysis["pooled"]
        if (
            pooled["n"] != s["injections"]
            or any(pooled[a] != counts[a] for a in ARMS)
            or set(analysis["hosts"]) != {str(t) for t in HOSTS}
            or not isinstance(analysis["cells"], list)
            or sum(c["n"] for c in analysis["cells"]) != s["injections"]
            or any(sum(c[a] for c in analysis["cells"]) != counts[a] for a in ARMS)
        ):
            raise ValueError("Calibration analysis disagrees with checkpoints")
    return report


def final_result(db, recipe):
    """Read a complete, audited final.json from SQLite in one snapshot.

    This is a full history verification for an explicit export, not a polling API.
    """
    if not isinstance(recipe, str) or not HEX.fullmatch(recipe):
        raise KeyError("Invalid calibration recipe")
    active = db.in_transaction
    if not active:
        db.execute("BEGIN")
    try:
        row = db.execute(
            "SELECT * FROM calibration_heads WHERE recipe=?", (recipe,)
        ).fetchone()
        if row is None:
            raise KeyError("Unknown calibration recipe")
        try:
            s = _head(row)
            if (
                s["completed"] == TOTAL
                and db.execute(
                    "SELECT 1 FROM calibration_files WHERE recipe=? AND slot=-1",
                    (recipe,),
                ).fetchone()
            ):
                return _audit(db, s)
        except (
            KeyError,
            TypeError,
            IndexError,
            ArithmeticError,
            RecursionError,
        ) as exc:
            raise ValueError("Malformed calibration history") from exc
        raise KeyError("Calibration report unavailable")
    finally:
        if not active:
            db.rollback()


def invalid(db):
    """Check immutable study files, prefixes and metadata inside an online backup."""
    if db.execute("PRAGMA user_version").fetchone()[0] < 8:
        return []
    active = db.in_transaction
    if not active:
        db.execute("BEGIN")
    issues = []
    try:
        for row in db.execute("SELECT * FROM calibration_heads"):
            try:
                _audit(db, _head(row))
            except (ValueError, KeyError, TypeError, IndexError, ArithmeticError):
                issues.append("calibration " + str(row[0]))
        return issues
    finally:
        if not active:
            db.rollback()


def _publish(path, raw):
    if path.is_symlink() or path.exists():
        if _read(path) != raw:
            raise ValueError("Conflicting calibration file")
        return
    with TemporaryDirectory(dir=path.parent) as tmp:
        staged = Path(tmp) / "data"
        with staged.open("xb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        if sha(staged) != _hash(raw):
            raise ValueError("Calibration write failed verification")
        os.link(staged, path)


def restore_files(store, output):
    """Recreate absent files for the latest recipe. Never overwrite a local result."""
    output = _directory(Path(output))
    if output.resolve().is_relative_to(store.root):
        raise ValueError("Keep synthetic studies outside the science object store")
    with store.db() as db:
        db.execute("BEGIN")
        s = latest(db)
        if not s:
            return None
        _audit(db, s)
        key = s["recipe"]
        raw = encode(s).encode()
        paths = _paths(output, s)
        summary = output / "summary.json"
        if (summary.exists() or summary.is_symlink()) and _read(summary) != raw:
            raise ValueError("Existing calibration summary differs from snapshot")
        existing = _trial_names(paths[1], 0, s["completed"])
        # Resolve conflicts before writing anything, including duplicate trial slots.
        missing = []
        for slot, digest in db.execute(
            "SELECT slot,digest FROM calibration_files WHERE recipe=?", (key,)
        ):
            if slot in existing and existing[slot] != digest:
                raise ValueError("Conflicting trial in calibration destination")
            path = _path(paths, slot, digest)
            if path.exists() or path.is_symlink():
                if _hash(_read(path)) != digest:
                    raise ValueError("Different calibration file already present")
            else:
                missing.append((slot, path))
        paths[1].mkdir(parents=True, exist_ok=True)
        for slot, path in missing:
            payload = db.execute(
                "SELECT payload FROM calibration_files WHERE recipe=? AND slot=?",
                (key, slot),
            ).fetchone()[0]
            _publish(path, payload)
        sync_dir(paths[1])
        sync_dir(paths[0])
        _publish(summary, raw)
        sync_dir(output)
        sync_dir(output.parent)
        return s
