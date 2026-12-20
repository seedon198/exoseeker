"""Private annotations on completed validation reports. No outbound actions."""

import json
import math
import re
import sqlite3
import time
import unicodedata
from pathlib import Path

from .store import identity

STAGES = (
    "detected",
    "investigating",
    "novelty_review",
    "internal_review",
    "drafting",
    "inconclusive",
    "false_positive",
)
_SCHEMA = Path(__file__).with_name("casebook_v1.sql")
_OBJECTS = {
    "casebook_v1",
    "casebook_v1_heads",
    "casebook_v1_next",
    "casebook_v1_head",
    "casebook_v1_update",
    "casebook_v1_delete",
}


class Conflict(ValueError):
    """Another edit was committed since the user read this run."""


class IntegrityError(ValueError):
    """Stored history or provenance failed verification."""


def _installed(db):
    names = {
        name
        for (name,) in db.execute(
            "SELECT name FROM sqlite_master WHERE name GLOB 'casebook_v1*'"
        )
    }
    if names and names != _OBJECTS:
        raise IntegrityError("Incomplete casebook schema")
    return bool(names)


def _install(db):
    # executescript would implicitly commit the caller's transaction.
    if db.execute("PRAGMA user_version").fetchone()[0] != 13:
        raise IntegrityError("Case history requires store schema 13")
    statement = ""
    for line in _SCHEMA.read_text(encoding="utf-8").splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            db.execute(statement)
            statement = ""
    if statement.strip() or not _installed(db):
        raise IntegrityError("Incomplete casebook migration")


def _control(db, run_id, *, require_complete=True):
    from .pipeline import pins

    row = db.execute(
        """SELECT j.state,j.tic,r.manifest FROM runs r JOIN jobs j USING(id)
           WHERE id=? AND j.stage='report'""",
        (run_id,),
    ).fetchone()
    if not row or (require_complete and row[0] != "completed"):
        raise KeyError("A completed control report is required")
    try:
        manifest = json.loads(row[2])
        approved = pins(row[1])
        if (
            manifest["sample"] == "development"
            and manifest["tic"] == row[1]
            and manifest["products"]
            and all(
                approved[p["name"]] == p["sha256"]
                and p["sector"] == int(p["name"].split("-")[1][1:])
                for p in manifest["products"]
            )
        ):
            return
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise IntegrityError("Invalid control manifest") from exc
    raise IntegrityError("Expected a pinned development control")


def _validate(stage, note, reference, evidence_id):
    if stage not in STAGES:
        raise ValueError("Unknown local review stage")
    for text, limit in ((note, 2000), (reference, 400)):
        if (
            not isinstance(text, str)
            or len(text) > limit
            or any(
                c not in "\r\n\t" and unicodedata.category(c) in ("Cc", "Cs")
                for c in text
            )
        ):
            raise ValueError("Use plain text within the length limits")
    if not any(c.isprintable() and not c.isspace() for c in note):
        raise ValueError("Provide a reason for this entry")
    if not isinstance(evidence_id, str) or not re.fullmatch(
        "[0-9a-f]{64}", evidence_id
    ):
        raise ValueError("Invalid evidence digest")


def _digest(run_id, previous, entry):
    return identity(["exoseeker.casebook.v1", run_id, previous, entry])


def _history(db, run_id):
    history = []
    previous = None
    # Read the head and its entire chain in a single SQLite snapshot. A
    # concurrent append cannot be mistaken for a truncated history.
    rows = db.execute(
        """SELECT h.revision,h.digest,e.revision,e.stage,e.note,e.reference,
                  e.evidence_id,e.created,e.digest
           FROM (SELECT ? AS run) LEFT JOIN casebook_v1_heads h USING(run)
           LEFT JOIN casebook_v1 e USING(run) ORDER BY e.revision""",
        (run_id,),
    )
    for head, last, rev, stage, note, ref, evidence, created, digest in rows:
        if rev is None:
            if head is not None:
                raise IntegrityError("Missing case history")
            return [], None
        try:
            _validate(stage, note, ref, evidence)
        except ValueError as exc:
            raise IntegrityError("Invalid case history fields") from exc
        entry = dict(
            revision=rev,
            stage=stage,
            note=note,
            reference=ref,
            evidence_id=evidence,
            created=created,
        )
        if (
            rev != len(history) + 1
            or not isinstance(created, float)
            or not math.isfinite(created)
            or created <= 0
            or digest != _digest(run_id, previous, entry)
        ):
            raise IntegrityError("Invalid case history chain")
        history.append(entry)
        previous = digest
    if head != len(history) or last != previous:
        raise IntegrityError("Invalid case history head")
    return history, previous


def _summary(history):
    latest = history[-1] if history else {}
    return dict(
        stage=latest.get("stage", "detected"),
        revision=len(history),
        evidence_id=latest.get("evidence_id"),
        history=history,
    )


def summary(db, run_id):
    """Return the verified local history in revision order without writing."""
    _control(db, run_id)
    return _summary(_history(db, run_id)[0] if _installed(db) else [])


def append(db, run_id, *, revision, stage, note, reference, evidence_id):
    """Append against the viewed revision in the caller's write transaction."""
    if not db.in_transaction:
        raise RuntimeError("Use store.db(True) to record case history")
    if type(revision) is not int or revision < 0:
        raise ValueError("Invalid case revision")
    _validate(stage, note, reference, evidence_id)
    _control(db, run_id)
    installed = _installed(db)
    history, previous = _history(db, run_id) if installed else ([], None)
    if revision != len(history):
        raise Conflict("Case history changed. Reload before saving.")
    if not installed:
        _install(db)
    entry = dict(
        revision=revision + 1,
        stage=stage,
        note=note,
        reference=reference,
        evidence_id=evidence_id,
        created=time.time(),
    )
    db.execute(
        """INSERT INTO casebook_v1(run,revision,stage,note,reference,evidence_id,created,digest)
           VALUES(:run,:revision,:stage,:note,:reference,:evidence_id,:created,:digest)""",
        dict(run=run_id, digest=_digest(run_id, previous, entry), **entry),
    )
    return summary(db, run_id)


def invalid(db):
    """Audit live and snapshot connections, including pre-extension stores."""
    issues = []
    try:
        if not _installed(db):
            return []
        for (run_id,) in db.execute(
            "SELECT run FROM casebook_v1_heads UNION SELECT run FROM casebook_v1"
        ):
            try:
                # Rebuilding a damaged report temporarily requeues its job.
                _control(db, run_id, require_complete=False)
                _history(db, run_id)
            except (KeyError, IntegrityError):
                issues.append(f"casebook {run_id}")
    except (IntegrityError, sqlite3.DatabaseError):
        issues.append("casebook schema or database")
    return issues
