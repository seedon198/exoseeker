"""Local control rehearsals. No remote destinations, release states or uploads."""

import hashlib
import time
import zipfile

from fastapi import HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field

from . import casebook, dossier, submission_checks, supplement
from .store import identity

DIGEST = r"^[0-9a-f]{64}$"


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    revision: int = Field(ge=0)
    evidence_id: str = Field(pattern=DIGEST)
    stage: str = Field(max_length=40)
    note: str = Field(min_length=1, max_length=2000)
    reference: str = Field(default="", max_length=400)


def snapshot(store, db, row, report_view):
    """Bind the science projection and all exportable bytes to one SQLite snapshot."""
    key = row["id"]
    report = report_view(store, db, row)
    evidence = supplement.package(store, key, snapshot=db)
    dossier.verify(report, evidence)
    return report, evidence, identity([report, hashlib.sha256(evidence).hexdigest()])


def install(app, store, report_rows, report_view):
    def load(db, key):
        if not db.in_transaction:
            db.execute("BEGIN")
        row = db.execute(
            report_rows + " WHERE r.id=? AND j.state='completed'", (key,)
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Completed control unavailable")
        try:
            return snapshot(store, db, row, report_view)
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            zipfile.BadZipFile,
        ) as exc:
            raise HTTPException(503, "Evidence could not be verified") from exc

    def current(db, key, report, digest, as_of):
        try:
            book = casebook.summary(db, key)
            checks = submission_checks.assess(report, as_of)
        except (ValueError, TypeError, KeyError, IndexError) as exc:
            raise HTTPException(503, "Case or assessment failed verification") from exc
        last = book["evidence_id"]
        return dict(
            **checks,
            run=key,
            revision=book["revision"],
            history=book["history"],
            stage=book["stage"],
            stages=casebook.STAGES,
            evidence_id=digest,
            last_evidence_id=last,
            stale=last is not None and last != digest,
            external_release=False,
        )

    def workspace(db, key, report, digest):
        """Include a private index of local decisions, separate from export."""
        record = current(db, key, report, digest, time.time())
        index = []
        for (run,) in db.execute(
            "SELECT r.id FROM runs r JOIN jobs j USING(id) "
            "WHERE j.state='completed' AND j.stage='report' ORDER BY r.created DESC"
        ):
            try:
                book = record if run == key else casebook.summary(db, run)
            except (KeyError, ValueError):
                index.append(
                    dict(run=run, stage="unavailable", revision=None, updated=None)
                )
                continue
            entries = book["history"]
            index.append(
                dict(
                    run=run,
                    stage=book["stage"],
                    revision=book["revision"],
                    updated=entries[-1]["created"] if entries else None,
                )
            )
        return record | dict(
            cases=sorted(index, key=lambda r: r["updated"] or 0, reverse=True)
        )

    @app.get("/api/submissions/{key}")
    def inspect(key: str):
        with store.db() as db:
            report, _, digest = load(db, key)
            return workspace(db, key, report, digest)

    @app.post("/api/submissions/{key}")
    def record(key: str, body: Entry):
        with store.db(True) as db:
            report, _, digest = load(db, key)
            if body.evidence_id != digest:
                raise HTTPException(409, "Evidence changed. Check the latest version.")
            try:
                casebook.append(db, key, **body.model_dump())
            except casebook.Conflict as exc:
                raise HTTPException(
                    409, "New review available. Check the history."
                ) from exc
            except casebook.IntegrityError as exc:
                raise HTTPException(503, "Case history failed verification") from exc
            except ValueError as exc:
                raise HTTPException(422, "Check the stage, note and reference") from exc
            return workspace(db, key, report, digest)

    @app.get("/submissions/{key}/draft.zip")
    def draft(
        key: str,
        revision: int = Query(ge=0),
        evidence_id: str = Query(pattern=DIGEST),
        as_of: float = Query(ge=0, allow_inf_nan=False),
    ):
        if not 0 <= time.time() - as_of <= 86400:
            raise HTTPException(409, "Refresh the assessment before export")
        with store.db() as db:
            report, evidence, digest = load(db, key)
            assessment = current(db, key, report, digest, as_of)
            if revision != assessment["revision"] or evidence_id != digest:
                raise HTTPException(
                    409, "Case changed. Review the latest evidence before export."
                )
        try:
            payload = dossier.build(report, assessment, evidence)
        except (
            OSError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
            zipfile.BadZipFile,
        ) as exc:
            raise HTTPException(503, "Draft verification failed") from exc
        return Response(
            payload,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="rehearsal-{key[:12]}-r{revision}.zip"'
            },
        )
