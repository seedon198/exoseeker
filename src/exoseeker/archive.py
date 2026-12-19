"""Reconcile one complete CAOM page per control host. Never execute archive content."""

import json
import time

import requests

from .pipeline import CONTROLS, schedule
from .store import encode, identity

ENDPOINT = "https://mast.stsci.edu/api/v0/invoke"
COLUMNS = "obsid,obs_id,sequence_number,target_name,dataRights,provenance_name,dataURL,t_obs_release,t_exptime"


def inventory(tic):
    filters = {
        "target_name": str(tic),
        "obs_collection": "TESS",
        "provenance_name": "SPOC",
    }
    body = {
        "service": "Mast.Caom.Filtered",
        "params": {
            "columns": COLUMNS,
            "filters": [{"paramName": k, "values": [v]} for k, v in filters.items()],
        },
        "format": "json",
        "pagesize": 500,
        "page": 1,
    }
    with requests.Session() as client:
        client.trust_env = False
        with client.post(
            ENDPOINT,
            data={"request": encode(body)},
            timeout=(10, 30),
            stream=True,
            allow_redirects=False,
        ) as response:
            response.raise_for_status()
            buf = bytearray()
            for chunk in response.iter_content(65536):
                buf.extend(chunk)
                if len(buf) > 1024 * 1024:
                    raise ValueError("CAOM response exceeds limit")
    payload = json.loads(buf)
    rows = payload["data"]
    if (
        payload["status"] != "COMPLETE"
        or not rows
        or len(rows) != payload["paging"]["rowsFiltered"]
    ):
        raise ValueError("Incomplete inventory, preserving previous cursor")
    for row in rows:
        if str(row["target_name"]) != str(tic) or row["provenance_name"] != "SPOC":
            raise ValueError("Unexpected CAOM target")
    return sorted(rows, key=encode)


def sync_one(store, interval):
    now = time.time()
    with store.db(True) as db:
        db.executemany(
            "INSERT OR IGNORE INTO cursors(tic,due) VALUES(?,0)",
            [(int(k),) for k in CONTROLS],
        )
        row = db.execute(
            """SELECT * FROM cursors WHERE due<=?
                AND tic NOT IN (SELECT t.tic FROM campaign_targets t JOIN current_campaigns c ON c.id=t.campaign WHERE c.state='active')
                ORDER BY due,tic LIMIT 1""",
            (now,),
        ).fetchone()
        if row is None:
            return False
        tic = row["tic"]
        db.execute("UPDATE cursors SET due=? WHERE tic=?", (now + 180, tic))
    try:
        rows = inventory(tic)
        key = identity(rows)
        products = CONTROLS[str(tic)]["products"]
        public = {r["dataURL"] for r in rows if r["dataRights"] == "PUBLIC"}
        permitted = sorted(
            int(n.split("-")[1][1:])
            for n in products
            if "mast:TESS/product/" + n in public
        )
        # Replay after a crash before cursor commit is safe because scheduling is idempotent.
        if 2 in permitted:
            schedule(store, tic, [2])
            if len(permitted) > 1:
                schedule(store, tic, permitted)
        with store.db(True) as db:
            db.execute(
                "INSERT OR IGNORE INTO inventory VALUES(?,?,?,?)",
                (tic, key, now, encode(rows)),
            )
            db.execute(
                "UPDATE cursors SET latest=?,success=?,due=?,failures=0,error=NULL WHERE tic=?",
                (key, now, now + interval, tic),
            )
            if key != row["latest"]:
                db.execute(
                    "INSERT INTO events(time,action,detail) VALUES (?,'CAOM inventory',?)",
                    (
                        now,
                        encode(
                            dict(tic=tic, rows=len(rows), eligible=permitted, key=key)
                        ),
                    ),
                )
    except Exception as exc:
        with store.db(True) as db:
            db.execute(
                "UPDATE cursors SET failures=failures+1,due=?,error=? WHERE tic=?",
                (
                    now + min(interval, 300 * 2 ** min(row["failures"], 8)),
                    str(exc)[:200],
                    tic,
                ),
            )
    return True
