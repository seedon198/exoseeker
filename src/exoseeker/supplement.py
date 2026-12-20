"""Package public scientific supplements without altering the original ZIP or including review notes."""

import hashlib
import io
import json
import zipfile
from contextlib import nullcontext

from . import followup
from .store import encode, identity, sha


def checked_catalog(db, key):
    """Read only the latest assessment, checking all its projected source rows."""
    recent = db.execute(
        "SELECT * FROM catalog_checks WHERE run=? ORDER BY checked DESC LIMIT 1",
        (key,),
    ).fetchone()
    if not recent:
        return None, {}
    summary = json.loads(recent["summary"])
    if identity([key, recent["checked"], summary]) != recent["id"]:
        raise ValueError("Damaged catalog check")
    snapshots = {}
    for item in summary["checks"]:
        snap = db.execute(
            "SELECT * FROM catalog_snapshots WHERE id=?", (item["snapshot"],)
        ).fetchone()
        if not snap:
            raise ValueError("Missing catalog snapshot")
        provenance = json.loads(snap["provenance"])
        records = json.loads(snap["records"])
        if (
            identity([provenance, snap["error"]]) != snap["id"]
            or (
                not snap["error"]
                and identity(records) != provenance.get("records_sha256")
            )
            or (snap["error"] and records)
        ):
            raise ValueError("Damaged catalog snapshot")
        snapshots[snap["id"]] = (provenance, records, snap["error"])
    return dict(id=recent["id"], checked=recent["checked"], summary=summary), snapshots


def package(store, key, *, snapshot=None):
    """Use the caller's transaction when assembling a submission draft."""
    with store.db() if snapshot is None else nullcontext(snapshot) as db:
        if snapshot is None:
            db.execute("BEGIN")
        elif not db.in_transaction:
            raise ValueError("Evidence needs a consistent snapshot")
        row = db.execute(
            "SELECT digest FROM jobs WHERE id=? AND stage='report' AND state='completed'",
            (key,),
        ).fetchone()
        if not row:
            raise KeyError("No complete report")
        digest = row["digest"]
        data = {}
        for r in db.execute(
            """SELECT e.payload,e.digest,e.algorithm,l.agreement FROM analysis_evidence e JOIN evidence_links l USING(digest)
                              WHERE l.run=? ORDER BY e.digest""",
            (key,),
        ):
            if hashlib.sha256(r["payload"]).hexdigest() != r["digest"]:
                raise ValueError("Evidence checksum mismatch")
            data[
                {
                    "Gaia DR3": "gaia/",
                    "TLS": "tls/",
                    "BATMAN": "fits/",
                    "aperture": "pixels/",
                }[r["algorithm"]]
                + r["digest"]
                + ".json"
            ] = r["payload"]
            data.setdefault("agreement.json", {})[r["digest"]] = r["agreement"]
        for item in followup.records(store, db, key):
            if item["state"] == "completed":
                data["sensitivity/" + item["sha256"] + ".json"] = item["report"]
        recent, snapshots = checked_catalog(db, key)
        if recent:
            data["catalogs/check.json"] = recent
            tic = db.execute("SELECT tic FROM jobs WHERE id=?", (key,)).fetchone()[0]
            for record_id, (provenance, records, error) in snapshots.items():
                data[f"catalogs/{record_id}.json"] = dict(
                    provenance=provenance,
                    host_rows=[x for x in records if x["tic"] == tic],
                    error=error,
                )
        diagnostics = db.execute(
            """SELECT j.digest,j.id,j.spec FROM run_diagnostics d JOIN jobs j ON d.job=j.id
                          WHERE d.run=? AND j.state='completed' ORDER BY j.created DESC LIMIT 1""",
            (key,),
        ).fetchone()
        if diagnostics:
            path = store.artifact(diagnostics["digest"])
            if sha(path) != diagnostics["digest"]:
                raise ValueError("Damaged diagnostic checkpoint")
            data["diagnostics.json"] = dict(
                diagnostics=json.loads(path.read_text()),
                job=diagnostics["id"],
                spec=json.loads(diagnostics["spec"]),
                sha256=diagnostics["digest"],
            )
    archive = store.artifact(digest).read_bytes()
    if hashlib.sha256(archive).hexdigest() != digest:
        raise ValueError("Damaged report")
    if not data:
        return archive
    out = io.BytesIO(archive)
    with zipfile.ZipFile(out, "a") as z:
        data["manifest.json"] = dict(
            run=key, base_report_sha256=digest, files=sorted(data)
        )
        for filename, payload in data.items():
            z.writestr(
                zipfile.ZipInfo("supplement/" + filename),
                payload if isinstance(payload, bytes) else encode(payload),
                compress_type=zipfile.ZIP_DEFLATED,
            )
    return out.getvalue()
