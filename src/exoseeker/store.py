"""SQLite stage graph. No scientific computation or network I/O under a write lock."""

import hashlib
import json
import os
import platform
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path

from . import __version__

SCHEMA = Path(__file__).with_name("schema.sql")
LEASE = 90


def encode(obj):
    return json.dumps(obj, allow_nan=False, sort_keys=True, separators=(",", ":"))


def identity(obj):
    return hashlib.sha256(encode(obj).encode()).hexdigest()


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def environment():
    return encode(
        dict(
            pipeline=__version__,
            python=platform.python_version(),
            platform=platform.platform(),
            dependencies={
                n: version(n)
                for n in ["astropy", "numpy", "scipy", "matplotlib", "batman-package"]
            },
            source={p.name: sha(p) for p in Path(__file__).parent.glob("*.py")},
        )
    )


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def invalid_evidence(db):
    """Verify research attachments without calling any external service."""
    issues = []
    version_number = db.execute("PRAGMA user_version").fetchone()[0]
    if version_number < 3:
        return issues
    for digest, payload in db.execute("SELECT digest,payload FROM analysis_evidence"):
        if hashlib.sha256(payload).hexdigest() != digest:
            issues.append("attachment " + digest)
    for key, meta, records, error in db.execute(
        "SELECT id,provenance,records,error FROM catalog_snapshots"
    ):
        info = json.loads(meta)
        if identity([info, error]) != key or (
            not error and info.get("records_sha256") != identity(json.loads(records))
        ):
            issues.append("catalog " + key)
    for key, run, checked, summary in db.execute(
        "SELECT id,run,checked,summary FROM catalog_checks"
    ):
        if identity([run, checked, json.loads(summary)]) != key:
            issues.append("check " + key)
    if version_number >= 6:
        from .associations import invalid_associations

        issues.extend(invalid_associations(db))
    if version_number >= 7:
        from .validation import validate_record

        for (key,) in db.execute("SELECT id FROM validation_records"):
            try:
                validate_record(db, key)
            except (KeyError, ValueError, TypeError):
                issues.append("validation " + key)
    if version_number >= 8:
        from .calibration_store import invalid

        issues.extend(invalid(db))
    if version_number >= 10:
        from . import inventory

        issues.extend(inventory.invalid(db))
    if version_number >= 11:
        from . import campaigns

        issues.extend(campaigns.invalid(db))
    if version_number >= 13:
        from . import casebook

        issues.extend(casebook.invalid(db))
    return issues


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.objects = self.root / "objects"
        self.objects.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "state.sqlite"
        with self.db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            v = db.execute("PRAGMA user_version").fetchone()[0]
            migrations = [
                SCHEMA,
                SCHEMA.with_name("002.sql"),
                SCHEMA.with_name("003.sql"),
                SCHEMA.with_name("004.sql"),
                SCHEMA.with_name("005.sql"),
                SCHEMA.with_name("006.sql"),
                SCHEMA.with_name("007.sql"),
                SCHEMA.with_name("008.sql"),
                SCHEMA.with_name("009.sql"),
                SCHEMA.with_name("010.sql"),
                SCHEMA.with_name("011.sql"),
                SCHEMA.with_name("012.sql"),
                SCHEMA.with_name("013.sql"),
            ]
            if v < 0 or v > len(migrations):
                raise RuntimeError(f"Unsupported schema {v}")
            for path in migrations[v:]:
                db.executescript(path.read_text())

    @contextmanager
    def db(self, write=False):
        db = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=FULL")
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    def artifact(self, digest):
        if not re.fullmatch("[a-f0-9]{64}", digest):
            raise ValueError("Invalid object digest")
        return self.objects / digest

    def setting(self, key, default=""):
        with self.db() as db:
            row = db.execute(
                "SELECT value FROM settings WHERE key=?", (key,)
            ).fetchone()
            return row[0] if row else default

    def set(self, key, value):
        with self.db(True) as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, value))

    def event(self, action, detail):
        with self.db(True) as db:
            db.execute(
                "INSERT INTO events(time,action,detail) VALUES (?,?,?)",
                (time.time(), action, detail),
            )

    @staticmethod
    def enqueue(db, tic, stage, config, parents=(), revision=1):
        spec = dict(
            tic=tic,
            stage=stage,
            config=config,
            parents=list(parents),
            revision=revision,
        )
        key = identity(spec)
        now = time.time()
        db.execute(
            """INSERT INTO jobs(id,tic,stage,spec,state,created,updated)
                  VALUES(?,?,?,?,'queued',?,?) ON CONFLICT(id) DO NOTHING""",
            (key, tic, stage, encode(spec), now, now),
        )
        db.executemany(
            "INSERT OR IGNORE INTO dependencies VALUES (?,?,?)",
            [(key, p, i) for i, p in enumerate(parents)],
        )
        return key

    def verify(self, repair=False):
        with self.db() as db:
            if (
                db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
                or db.execute("PRAGMA foreign_key_check").fetchone()
            ):
                raise RuntimeError("Database integrity failure")
            rows = db.execute(
                "SELECT id,digest FROM jobs WHERE state='completed'"
            ).fetchall()
            bad = invalid_evidence(db)
            assets = db.execute(
                "SELECT digest FROM source_assets UNION SELECT digest FROM validation_files"
            ).fetchall()
        for (digest,) in assets:
            path = self.artifact(digest)
            if not path.is_file() or sha(path) != digest:
                bad.append("source asset " + digest)
        if repair:
            for issue in bad:
                self.event("restore needed", issue)
        for key, digest in rows:
            path = self.artifact(digest)
            if not path.is_file() or sha(path) != digest:
                bad.append(key)
                if repair:
                    with self.db(True) as db:
                        db.execute(
                            """UPDATE jobs SET state='queued', updated=?, error='integrity failure'
                           WHERE id=? AND state='completed' AND digest=?""",
                            (time.time(), key, digest),
                        )
                        db.execute(
                            "INSERT INTO events(time,action,detail) VALUES (?,'invalidated',?)",
                            (time.time(), key),
                        )
        return bad

    def claim(self, deferred=()):
        now = time.time()
        with self.db(True) as db:
            expired = db.execute(
                "SELECT owner FROM jobs WHERE stage!='download' AND state='running' AND expires<=?",
                (now,),
            ).fetchall()
            for (token,) in expired:
                if re.fullmatch("[a-f0-9]{32}", token):
                    (self.objects / (token + ".part")).unlink(missing_ok=True)
            db.execute(
                """UPDATE attempts SET finished=?,outcome='abandoned' WHERE owner IN
                (SELECT owner FROM jobs WHERE state='running' AND expires<=?)""",
                (now, now),
            )
            db.execute(
                """UPDATE jobs SET state='queued',owner=NULL,expires=NULL,updated=?
                         WHERE state='running' AND expires<=?""",
                (now, now),
            )
            db.execute("CREATE TEMP TABLE deferred(id TEXT PRIMARY KEY)")
            db.executemany(
                "INSERT OR IGNORE INTO deferred VALUES(?)", [(k,) for k in deferred]
            )
            row = db.execute(
                """SELECT * FROM jobs j WHERE state IN ('queued','retry_pending') AND ready<=?
                AND NOT EXISTS (SELECT 1 FROM dependencies d JOIN jobs p ON d.parent=p.id
                   WHERE d.child=j.id AND p.state!='completed')
                AND (NOT EXISTS (SELECT 1 FROM managed_jobs WHERE job=j.id)
                OR EXISTS (SELECT 1 FROM managed_jobs cj JOIN current_campaigns c ON c.id=cj.campaign
                           WHERE cj.job=j.id AND c.state='active' AND c.id NOT IN (SELECT id FROM deferred)))
                ORDER BY created,id LIMIT 1""",
                (now,),
            ).fetchone()
            if not row:
                return None
            token = uuid.uuid4().hex
            db.execute(
                "UPDATE jobs SET state='running', owner=?,expires=?,updated=? WHERE id=?",
                (token, now + LEASE, now, row["id"]),
            )
            db.execute(
                "INSERT INTO attempts(owner,job,started,environment) VALUES (?,?,?,?)",
                (token, row["id"], now, environment()),
            )
            return dict(row) | dict(owner=token, state="running")

    def renew(self, owner):
        with self.db(True) as db:
            now = time.time()
            return db.execute(
                "UPDATE jobs SET expires=?,updated=? WHERE owner=? AND expires>?",
                (now + LEASE, now, owner, now),
            ).rowcount

    def inputs(self, job):
        with self.db() as db:
            rows = db.execute(
                """SELECT j.digest,j.state FROM dependencies d JOIN jobs j ON j.id=d.parent
                             WHERE d.child=? ORDER BY position""",
                (job["id"],),
            ).fetchall()
        paths = []
        for digest, state in rows:
            path = self.artifact(digest)
            if state != "completed" or not path.exists() or sha(path) != digest:
                self.verify(repair=True)
                raise OSError("Invalid upstream artifact")
            paths.append(path)
        return paths

    def publish(self, job, temp):
        digest = sha(temp)
        if job["digest"] and job["digest"] != digest:
            raise ValueError(
                "Rebuilt output changed. Preserve history and schedule a new revision."
            )
        path = self.artifact(digest)
        with temp.open("rb") as f:
            os.fsync(f.fileno())
        os.replace(temp, path)
        sync_dir(self.objects)
        if sha(path) != digest:
            raise OSError("Output failed verification")
        with self.db(True) as db:
            now = time.time()
            if not db.execute(
                """UPDATE jobs SET state='completed',digest=?,bytes=?,owner=NULL,expires=NULL,
                updated=?,error=NULL,failures=0 WHERE id=? AND owner=? AND expires>?""",
                (digest, path.stat().st_size, now, job["id"], job["owner"], now),
            ).rowcount:
                raise RuntimeError("Lost lease")
            db.execute(
                "UPDATE attempts SET finished=?,outcome='completed',digest=? WHERE owner=?",
                (now, digest, job["owner"]),
            )
            if job["stage"] == "compare":
                db.execute(
                    "INSERT OR IGNORE INTO results VALUES(?,?,?)",
                    (job["id"], path.read_text(), now),
                )

    def fail(self, job, exc, permanent=False, max_tries=4):
        n = job["failures"] + 1
        state = "quarantined" if permanent or n >= max_tries else "retry_pending"
        error = f"{type(exc).__name__}: {str(exc).split('?')[0][:300]}"
        now = time.time()
        with self.db(True) as db:
            if db.execute(
                """UPDATE jobs SET state=?,owner=NULL,expires=NULL,failures=?,ready=?,updated=?,error=?
                        WHERE owner=?""",
                (
                    state,
                    n,
                    now + min(3600, 10 * 2 ** min(8, n - 1)),
                    now,
                    error,
                    job["owner"],
                ),
            ).rowcount:
                db.execute(
                    "UPDATE attempts SET finished=?,outcome=?,error=? WHERE owner=?",
                    (now, state, error, job["owner"]),
                )
        return error

    def retry(self, key):
        with self.db(True) as db:
            if not db.execute(
                """UPDATE jobs SET state='queued',ready=0,failures=0,updated=?
                 WHERE id=? AND state IN ('quarantined','failed','retry_pending')""",
                (time.time(), key),
            ).rowcount:
                raise ValueError("No such retryable job")
            db.execute(
                "INSERT INTO events(time,action,detail) VALUES (?,'retry',?)",
                (time.time(), key),
            )
