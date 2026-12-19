"""Package public scientific supplements without altering the original ZIP or including review notes."""

import hashlib
import io
import json
import zipfile

from .store import encode, sha


def package(store, key):
    with store.db() as db:
        db.execute("BEGIN")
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
                ("gaia/" if r["algorithm"] == "Gaia DR3" else "tls/")
                + r["digest"]
                + ".json"
            ] = r["payload"]
            data.setdefault("agreement.json", {})[r["digest"]] = r["agreement"]
        recent = db.execute(
            "SELECT * FROM catalog_checks WHERE run=? ORDER BY checked DESC LIMIT 1",
            (key,),
        ).fetchone()
        if recent:
            summary = json.loads(recent["summary"])
            data["catalogs/check.json"] = dict(
                id=recent["id"], checked=recent["checked"], summary=summary
            )
            for item in summary["checks"]:
                snap = db.execute(
                    "SELECT * FROM catalog_snapshots WHERE id=?", (item["snapshot"],)
                ).fetchone()
                if not snap:
                    raise ValueError("Missing catalog snapshot")
                # Include projected rows for this host only.
                tic = db.execute("SELECT tic FROM jobs WHERE id=?", (key,)).fetchone()[
                    0
                ]
                data[f"catalogs/{snap['id']}.json"] = dict(
                    provenance=json.loads(snap["provenance"]),
                    host_rows=[
                        x for x in json.loads(snap["records"]) if x["tic"] == tic
                    ],
                    error=snap["error"],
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
