"""One durable CAOM page per request for one explicitly selected TESS TIC."""

import json
import math
import re
import time
from datetime import datetime
from email.utils import parsedate_to_datetime
from uuid import uuid4

import requests

from .store import encode, identity

MAX_PAGE = 2**20
MAX_ROWS = 2000
LEASE = 90
MAX_AGE = 600
URI = re.compile(
    r"mast:TESS/product/(tess([0-9]{13})-s([0-9]{4})-([0-9]{16})-([0-9]{4})-s)_lc\.fits"
)
ENDPOINT = "https://mast.stsci.edu/api/v0/invoke"
FIELDS = (
    "obsid,obs_id,sequence_number,target_name,dataRights,provenance_name,"
    "dataURL,t_obs_release,t_exptime,obs_collection"
)


def _integer(n, lo, hi):
    if type(n) is not int or not lo <= n <= hi:
        raise ValueError("Invalid CAOM integer or budget")
    return n


def _tic(tic):
    return _integer(tic, 1, 10**16 - 1)


def _query(tic, page, size):
    filters = {
        "target_name": str(tic),
        "obs_collection": "TESS",
        "provenance_name": "SPOC",
    }
    return {
        "service": "Mast.Caom.Filtered",
        "params": {
            "columns": FIELDS,
            "filters": [{"paramName": k, "values": [v]} for k, v in filters.items()],
        },
        "format": "json",
        "pagesize": size,
        "page": page,
    }


class Deferred(OSError):
    def __init__(self, message, delay=0):
        super().__init__(message)
        self.delay = delay


def _delay(value):
    if not value:
        return 0
    try:
        delay = (
            int(value)
            if value.isdecimal()
            else parsedate_to_datetime(value).timestamp() - time.time()
        )
        return min(604800, max(0, delay))
    except (ValueError, TypeError, OverflowError, OSError):
        return 0


def _fetch(tic, page, size, store, budget):
    started = time.monotonic()
    with requests.Session() as client:
        client.trust_env = False
        with client.post(
            ENDPOINT,
            data={"request": encode(_query(tic, page, size))},
            timeout=(8, 15),
            stream=True,
            allow_redirects=False,
            headers={"Accept-Encoding": "identity"},
        ) as response:
            if response.status_code != 200:
                raise Deferred(
                    f"CAOM HTTP {response.status_code}",
                    _delay(response.headers.get("Retry-After")),
                )
            if (
                response.headers.get("Content-Encoding", "identity").lower()
                != "identity"
                or response.headers.get("Content-Type", "").split(";")[0].lower()
                != "application/json"
                or int(response.headers.get("Content-Length", 0)) > MAX_PAGE
            ):
                raise ValueError("Unexpected CAOM response")
            buf = bytearray()
            if budget is not None:
                from .budgets import chunks

                stream = chunks(store, budget, response, max_bytes=MAX_PAGE)
            else:
                stream = response.iter_content(16384)
            for chunk in stream:
                if len(buf) + len(chunk) > MAX_PAGE:
                    raise ValueError("Oversize CAOM page")
                if time.monotonic() - started > 40:
                    raise Deferred("CAOM time limit")
                buf.extend(chunk)
    return json.loads(buf)


def _product(tic, row):
    """Retain only obsid for excluded rows, enough to detect page overlap."""
    if not isinstance(row, dict) or (
        row["obs_collection"] != "TESS"
        or row["provenance_name"] != "SPOC"
        or row["target_name"] != str(tic)
        or not isinstance(row["dataRights"], str)
    ):
        raise ValueError("CAOM target or provenance mismatch")
    oid = _integer(row["obsid"], 1, 2**63 - 1)
    uri = row["dataURL"]
    rights = row["dataRights"].upper()
    if rights not in ("PUBLIC", "EXCLUSIVE_ACCESS", "RESTRICTED"):
        raise ValueError("Unknown CAOM data rights")
    if rights != "PUBLIC":
        return [oid, None]
    if not isinstance(uri, str) or len(uri) > 512:
        raise ValueError("Invalid CAOM URI")
    if uri.endswith(("-a_fast-lc.fits", "_dvt.fits")):
        return [oid, None]
    match = URI.fullmatch(uri)
    sector = _integer(row["sequence_number"], 1, 9999)
    release = row["t_obs_release"]
    if (
        not match
        or row["obs_id"] != match[1]
        or int(match[3]) != sector
        or int(match[4]) != tic
        or row["t_exptime"] != 120
        or type(release) not in (int, float)
        or not 58000 <= release <= 100000
        or datetime.strptime(match[2], "%Y%j%H%M%S").strftime("%Y%j%H%M%S") != match[2]
    ):
        raise ValueError("Inconsistent CAOM light curve")
    name = match[1] + "_lc.fits"
    item = dict(
        tic=tic,
        sector=sector,
        name=name,
        product=name,
        uri=uri,
        obsid=oid,
        obs_id=match[1],
        release_mjd=float(release),
        cadence_s=120,
        version=match[5],
    )
    return [oid, item]


def _unpack(payload, tic, page, size, limit, previous):
    if payload.get("status") in ("EXECUTING", "QUEUED"):
        raise Deferred("CAOM executing")
    if payload.get("status") != "COMPLETE":
        raise ValueError("Incomplete CAOM result")
    paging, data = payload["paging"], payload["data"]
    total = _integer(paging["rowsFiltered"], 0, limit)
    pages = math.ceil(total / size)
    if (
        not isinstance(data, list)
        or any(
            type(paging[k]) is not int
            for k in ("page", "pageSize", "rows", "pagesFiltered")
        )
        or page > max(1, pages)
        or paging["page"] != page
        or paging["pageSize"] != size
        or paging["pagesFiltered"] != pages
        or paging["rows"] != len(data)
        or len(data) != min(size, total - (page - 1) * size)
        or (page > 1 and total != previous)
    ):
        raise ValueError("CAOM paging mismatch")
    return total, [_product(tic, r) for r in data]


def status(db, tic):
    """UTC Unix times. Page is the next page to request."""
    names = "tic,due,success,error,failures,page,latest,total,page_size,expires"
    row = db.execute(
        f"SELECT {names} FROM caom_cursors WHERE tic=?", (_tic(tic),)
    ).fetchone()
    if row:
        return dict(zip(names.split(","), row))
    return dict(
        tic=tic,
        due=0,
        success=None,
        error=None,
        failures=0,
        page=1,
        latest=None,
        total=None,
        page_size=None,
        expires=0,
    )


def _verified(raw, digest, keys):
    rows = json.loads(raw)
    if not isinstance(rows, list) or identity([*keys, rows]) != digest:
        raise ValueError("Corrupt CAOM metadata")
    return rows


def _snapshot(db, tic, key):
    row = db.execute(
        "SELECT rows_json FROM caom_snapshots WHERE tic=? AND digest=?", (tic, key)
    ).fetchone()
    if not row:
        raise ValueError("Missing CAOM snapshot")
    products = _verified(row[0], key, [tic])
    result = []
    for digest in products:
        stored = db.execute(
            "SELECT sector,product,metadata FROM caom_versions WHERE tic=? AND digest=?",
            (tic, digest),
        ).fetchone()
        if not stored:
            raise ValueError("Missing CAOM version")
        item = json.loads(stored[2])
        if identity(item) != digest or (
            item["tic"],
            item["sector"],
            item["product"],
        ) != (tic, stored[0], stored[1]):
            raise ValueError("Changed CAOM version")
        result.append(item | dict(digest=digest))
    return result


def current(db, tic):
    """Read the last published result even if a newer scan is incomplete."""
    key = status(db, tic)["latest"]
    return _snapshot(db, tic, key) if key else []


def _stage(db, state):
    tic, size, total = state["tic"], state["page_size"], state["total"]
    combined = []
    for page, digest, raw in db.execute(
        "SELECT page,digest,rows_json FROM caom_stage WHERE tic=? ORDER BY page", (tic,)
    ):
        rows = _verified(raw, digest, [tic, page, size, total])
        if page != len(combined) // size + 1 or len(rows) != size:
            raise ValueError("Inconsistent CAOM staging")
        combined.extend(rows)
    if len(combined) != (state["page"] - 1) * size:
        raise ValueError("Missing CAOM page")
    return combined


def invalid(db):
    if db.execute("PRAGMA user_version").fetchone()[0] < 10:
        return []
    issues = []
    active = db.in_transaction
    if not active:
        db.execute("BEGIN")
    try:
        for tic, latest in db.execute("SELECT tic,latest FROM caom_cursors"):
            try:
                _stage(db, status(db, tic))
                last = db.execute(
                    "SELECT digest FROM caom_history WHERE tic=? ORDER BY id DESC LIMIT 1",
                    (tic,),
                ).fetchone()
                if latest != (last[0] if last else None):
                    raise ValueError("CAOM history mismatch")
                for (key,) in db.execute(
                    "SELECT digest FROM caom_snapshots WHERE tic=?", (tic,)
                ):
                    _snapshot(db, tic, key)
            except (ValueError, TypeError, KeyError, IndexError, RecursionError):
                issues.append(f"CAOM TIC {tic}")
        return issues
    finally:
        if not active:
            db.rollback()


def _commit(db, state, total, rows, now, interval, spacing):
    tic, page, size = state["tic"], state["page"], state["page_size"]
    all_rows = _stage(db, state) + rows
    if len({r[0] for r in all_rows}) != len(all_rows):
        raise ValueError("Repeated CAOM observation")
    items = [item for _, item in all_rows if item]
    if len({i["product"] for i in items}) != len(items):
        raise ValueError("Duplicate CAOM product")
    changed = False
    key, success = state["latest"], state["success"]
    if len(all_rows) < total:
        digest = identity([tic, page, size, total, rows])
        db.execute(
            "INSERT INTO caom_stage VALUES(?,?,?,?,?)",
            (tic, page, now, digest, encode(rows)),
        )
        page += 1
        due = now + spacing
        action = "staged"
    else:
        items.sort(key=lambda i: (i["sector"], i["product"]))
        ids = [identity(i) for i in items]
        key = identity([tic, ids])
        changed = key != state["latest"]
        if changed:
            db.executemany(
                "INSERT OR IGNORE INTO caom_versions VALUES(?,?,?,?,?,?)",
                [
                    (tic, h, i["sector"], i["product"], now, encode(i))
                    for h, i in zip(ids, items)
                ],
            )
            db.execute(
                "INSERT OR IGNORE INTO caom_snapshots VALUES(?,?,?,?)",
                (tic, key, now, encode(ids)),
            )
            db.execute(
                "INSERT INTO caom_history(tic,changed,digest) VALUES(?,?,?)",
                (tic, now, key),
            )
        # Verify previously deduplicated rows too, before advancing last success.
        _snapshot(db, tic, key)
        db.execute("DELETE FROM caom_stage WHERE tic=?", (tic,))
        page, success, due, action = 1, now, now + interval, "complete"
    db.execute(
        """UPDATE caom_cursors SET latest=?,success=?,due=?,page=?,total=?,
        failures=0,error=NULL,lease=NULL,expires=0 WHERE tic=?""",
        (key, success, due, page, total, tic),
    )
    return status(db, tic) | dict(action=action, changed=changed)


def _owned(db, tic, token, now):
    return db.execute(
        "SELECT 1 FROM caom_cursors WHERE tic=? AND lease=? AND expires>?",
        (tic, token, now),
    ).fetchone()


def _reset(db, tic, size):
    db.execute("DELETE FROM caom_stage WHERE tic=?", (tic,))
    db.execute(
        "UPDATE caom_cursors SET page=1,page_size=?,total=NULL WHERE tic=?", (size, tic)
    )


def sync_page(
    store,
    tic,
    *,
    interval=86400,
    page_size=100,
    max_rows=1000,
    min_spacing=2,
    budget=None,
):
    """Reserve a due page, perform at most one POST and atomically advance.

    The caller selects the explicit TIC, screens local resource pressure and
    decides whether an inventory change matters to an approved experiment.
    This function never requests archive products or enqueues jobs.
    """
    _tic(tic)
    _integer(max_rows, 1, MAX_ROWS)
    _integer(page_size, 1, 500)
    page_size = min(page_size, max_rows)
    for value, lo, hi in ((interval, 60, 365 * 86400), (min_spacing, 1, 300)):
        if type(value) not in (float, int) or not lo <= value <= hi:
            raise ValueError("Invalid CAOM interval")
    token = uuid4().hex
    with store.db(True) as db:
        now = time.time()
        state = status(db, tic)
        if state["expires"] > now:
            return state | dict(action="busy", changed=False)
        throttle = db.execute("SELECT due FROM caom_throttle WHERE id=1").fetchone()[0]
        if max(state["due"], throttle) > now:
            return state | dict(
                action="idle", changed=False, due=max(state["due"], throttle)
            )
        db.execute(
            "INSERT OR IGNORE INTO caom_cursors(tic,page_size) VALUES(?,?)",
            (tic, page_size),
        )
        last = db.execute(
            "SELECT received FROM caom_stage WHERE tic=? ORDER BY page DESC LIMIT 1",
            (tic,),
        ).fetchone()
        if state["page_size"] != page_size or (
            state["page"] > 1
            and (
                not last or last[0] + MAX_AGE <= now or (state["total"] or 0) > max_rows
            )
        ):
            _reset(db, tic, page_size)
        db.execute(
            "UPDATE caom_cursors SET lease=?,expires=? WHERE tic=?",
            (token, now + LEASE, tic),
        )
        db.execute("UPDATE caom_throttle SET due=? WHERE id=1", (now + min_spacing,))
        state = status(db, tic)
    try:
        if budget is not None:
            from .budgets import reserve_request

            delay = reserve_request(store, budget)
            if delay:
                with store.db(True) as db:
                    db.execute(
                        "UPDATE caom_cursors SET lease=NULL,expires=0,due=? WHERE tic=? AND lease=?",
                        (time.time() + delay, tic, token),
                    )
                    return status(db, tic) | dict(action="idle", changed=False)
        payload = _fetch(tic, state["page"], page_size, store, budget)
        total, rows = _unpack(
            payload, tic, state["page"], page_size, max_rows, state["total"]
        )
        with store.db(True) as db:
            now = time.time()
            if not _owned(db, tic, token, now):
                return status(db, tic) | dict(action="busy", changed=False)
            return _commit(db, state, total, rows, now, interval, min_spacing)
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        OverflowError,
        RecursionError,
        AttributeError,
    ) as exc:
        temporary = isinstance(exc, OSError)
        after = exc.delay if isinstance(exc, Deferred) else 0
        message = (
            str(exc)
            if isinstance(exc, Deferred)
            else (
                f"CAOM transport failure ({type(exc).__name__})"
                if temporary
                else "CAOM invalid response or staging"
            )
        )
        with store.db(True) as db:
            now = time.time()
            if not _owned(db, tic, token, now):
                return status(db, tic) | dict(action="busy", changed=False)
            if not temporary:
                _reset(db, tic, page_size)
            if after:
                db.execute(
                    "UPDATE caom_throttle SET due=max(due,?) WHERE id=1", (now + after,)
                )
            delay = max(after, min(21600, 30 * 2 ** min(10, state["failures"])))
            db.execute(
                """UPDATE caom_cursors SET due=?,failures=failures+1,
                error=?,lease=NULL,expires=0 WHERE tic=?""",
                (now + delay, message, tic),
            )
            return status(db, tic) | dict(action="error", changed=False)
