"""Local synthetic CAOM replies. No astronomy data or network requests."""

import json
import math
import sqlite3
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from exoseeker import budgets
from exoseeker import inventory as inv
from exoseeker.store import Store, encode

TIC = 7100000001


def row(n, version=111, **kw):
    name = f"tess2023066010203-s{n:04d}-{TIC:016d}-{version:04d}-s"
    return (
        dict(
            target_name=str(TIC),
            obsid=n,
            obs_id=name,
            sequence_number=n,
            provenance_name="SPOC",
            obs_collection="TESS",
            dataRights="PUBLIC",
            t_exptime=120,
            t_obs_release=60044,
            dataURL="mast:TESS/product/" + name + "_lc.fits",
        )
        | kw
    )


def page(rows, number=1, size=2):
    data = rows[(number - 1) * size : number * size]
    return dict(
        status="COMPLETE",
        data=data,
        paging=dict(
            rows=len(data),
            page=number,
            pageSize=size,
            rowsFiltered=len(rows),
            pagesFiltered=math.ceil(len(rows) / size),
        ),
    )


@pytest.fixture
def case(tmp_path, monkeypatch):
    ctx = SimpleNamespace(
        now=1000,
        rows=[row(1), row(2), row(3)],
        requests=[],
        store=Store(tmp_path / "scratch"),
    )
    monkeypatch.setattr(
        inv, "time", SimpleNamespace(time=lambda: ctx.now, monotonic=lambda: ctx.now)
    )

    def fetch(tic, n, size, store, budget):
        assert tic == TIC
        ctx.requests.append(n)
        return page(ctx.rows, n, size)

    monkeypatch.setattr(inv, "_fetch", fetch)
    ctx.fetch = fetch

    def step(**kw):
        options = dict(page_size=2, interval=60) | kw
        return inv.sync_page(ctx.store, TIC, **options)

    ctx.step = step
    return ctx


def visible(ctx):
    with ctx.store.db() as db:
        return inv.current(db, TIC)


def test_durable_staging_restore_reconciliation_and_reprocessing(case, tmp_path):
    c = case
    assert c.step()["action"] == "staged"
    assert visible(c) == [] and c.step()["action"] == "idle"
    new = Store(tmp_path / "restored")
    with c.store.db() as db, new.db() as copy:
        db.backup(copy)
    c.store = Store(new.root)
    c.now += 2
    first = c.step()
    assert first["action"] == "complete" and first["changed"] and first["page"] == 1
    assert c.requests == [1, 2] and len(visible(c)) == 3
    assert visible(c)[0]["version"] == "0111"
    original = visible(c)
    c.rows.reverse()
    c.now += 60
    assert c.step()["page"] == 2
    assert visible(c) == original
    c.now += 2
    same = c.step()
    assert not same["changed"] and same["latest"] == first["latest"]
    c.rows = [row(2), row(1, 113), row(4), row(3, t_obs_release=61000)]
    c.now += 60
    assert c.step()["action"] == "staged" and visible(c) == original
    c.now += 2
    assert c.step()["changed"]
    current = visible(c)
    assert [r["sector"] for r in current] == [1, 2, 3, 4]
    assert current[0]["version"] == "0113"
    assert current[1] == original[1] and current[2]["digest"] != original[2]["digest"]
    c.rows = []
    c.now += 60
    assert c.step()["changed"] and not visible(c)
    c.rows = [row(1), row(2), row(3)]
    c.now += 60
    c.step()
    c.now += 2
    assert c.step()["latest"] == first["latest"]
    with c.store.db() as db:
        db.row_factory = None
        assert inv.current(db, TIC) == original
        assert inv.invalid(db) == []
        assert db.execute("SELECT count(*) FROM caom_versions").fetchone()[0] == 6
        assert db.execute("SELECT count(*) FROM caom_history").fetchone()[0] == 4
        assert db.execute("SELECT count(*) FROM caom_snapshots").fetchone()[0] == 3
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM caom_history")


def test_excludes_other_products_and_unreleased(case):
    c = case
    c.rows = [
        row(1),
        row(2, dataRights="exclusive_access"),
        row(3, dataURL="mast:TESS/product/example-a_fast-lc.fits", t_exptime=20),
        row(4, dataURL="mast:TESS/product/example_dvt.fits"),
    ]
    assert c.step(page_size=4)["total"] == 4
    assert [item["sector"] for item in visible(c)] == [1]


@pytest.mark.parametrize(
    "bad",
    [
        dict(target_name="999"),
        dict(obs_collection="Kepler"),
        dict(provenance_name="QLP"),
        dict(dataURL="../not-s_lc.fits"),
        dict(dataURL=row(3)["dataURL"]),
        dict(sequence_number=5),
        dict(obs_id="unrelated"),
        dict(t_exptime=20),
        dict(t_obs_release=float("nan")),
        dict(dataRights="unknown"),
    ],
)
def test_malformed_keeps_valid_snapshot(case, bad):
    c = case
    c.rows = [row(1)]
    old = c.step()
    c.now += 60
    c.rows = [row(1), row(2, **bad)]
    error = c.step()
    assert error["action"] == "error" and error["latest"] == old["latest"]
    assert error["success"] == old["success"] and error["due"] == c.now + 30
    assert [i["sector"] for i in visible(c)] == [1]
    assert c.step()["action"] == "idle"
    c.now += 30
    assert c.step()["due"] == c.now + 60


@pytest.mark.parametrize(
    "problem", ["overlap", "growth", "damaged", "clock", "unexpected_page", "short"]
)
def test_reset_inconsistent_stage(case, problem, monkeypatch):
    c = case
    c.step()
    c.now += 2
    if problem == "overlap":
        c.rows[-1] = row(1)
    elif problem == "growth":
        c.rows.append(row(4))
    elif problem == "damaged":
        with c.store.db(True) as db:
            db.execute("UPDATE caom_stage SET rows_json='[]'")
            assert inv.invalid(db)
    elif problem == "clock":
        c.now += inv.MAX_AGE
        assert c.step()["action"] == "staged" and c.requests == [1, 1]
        return
    else:
        reply = page(c.rows, 2)
        if problem == "unexpected_page":
            reply["paging"]["page"] = 3
        else:
            reply["data"] = []
        monkeypatch.setattr(inv, "_fetch", lambda *_: reply)
    failed = c.step()
    assert failed["action"] == "error" and failed["page"] == 1 and not visible(c)
    with c.store.db() as db:
        assert db.execute("SELECT count(*) FROM caom_stage").fetchone()[0] == 0


def test_backoff_retry_after_and_transient_resume(case, monkeypatch):
    c = case
    c.step()
    c.now += 2

    def fail(*_):
        raise inv.Deferred("CAOM HTTP 429", 75)

    monkeypatch.setattr(inv, "_fetch", fail)
    status = c.step()
    assert (
        status["page"] == 2 and status["due"] == c.now + 75 and status["failures"] == 1
    )
    c.now += 30
    assert inv.sync_page(c.store, TIC + 1)["action"] == "idle"
    c.now += 45
    monkeypatch.setattr(inv, "_fetch", c.fetch)
    result = c.step()
    assert result["failures"] == 0 and result["error"] is None and len(visible(c)) == 3


def test_crash_expiry_and_late_worker(case, monkeypatch):
    c = case

    def crash(*_):
        raise KeyboardInterrupt

    monkeypatch.setattr(inv, "_fetch", crash)
    with pytest.raises(KeyboardInterrupt):
        c.step()
    assert c.step()["action"] == "busy"
    c.now += inv.LEASE

    def slow(*_):
        c.now += inv.LEASE
        monkeypatch.setattr(inv, "_fetch", c.fetch)
        assert c.step()["action"] == "staged"
        return page([row(4)])

    monkeypatch.setattr(inv, "_fetch", slow)
    assert c.step()["action"] == "busy" and visible(c) == []
    c.now += 2
    assert c.step()["action"] == "complete" and len(visible(c)) == 3


def test_limits_and_shared_pacing(case, monkeypatch):
    c = case
    for invalid in (True, 0, -1, "1", 10**16):
        with pytest.raises(ValueError):
            inv.sync_page(c.store, invalid)
    for kw in (dict(max_rows=2001), dict(interval=0), dict(page_size=501)):
        with pytest.raises(ValueError):
            c.step(**kw)
    monkeypatch.setattr(budgets, "reserve_request", lambda *_: 12)
    assert c.step(budget=object())["due"] == c.now + 12 and not c.requests
    c.now += 12
    assert c.step(max_rows=2)["action"] == "error"
    assert not visible(c)


def test_http_checks(monkeypatch):
    reply = SimpleNamespace(
        status_code=200, headers={"Content-Type": "application/json"}
    )

    def post(url, **kwargs):
        assert (
            url == inv.ENDPOINT and not kwargs["allow_redirects"] and kwargs["stream"]
        )
        body = json.loads(kwargs["data"]["request"])
        assert body["page"] == 3 and body["pagesize"] == 20
        assert body["params"]["filters"][0] == dict(
            paramName="target_name", values=[str(TIC)]
        )
        return nullcontext(reply)

    monkeypatch.setattr(
        inv.requests, "Session", lambda: nullcontext(SimpleNamespace(post=post))
    )
    reply.iter_content = lambda _: [encode(page([])).encode()]
    assert inv._fetch(TIC, 3, 20, None, None) == page([])
    reply.iter_content = lambda _: [b"x" * inv.MAX_PAGE, b"x"]
    with pytest.raises(ValueError, match="Oversize"):
        inv._fetch(TIC, 3, 20, None, None)
    reply.status_code = 429
    reply.headers["Retry-After"] = "120"
    with pytest.raises(inv.Deferred) as caught:
        inv._fetch(TIC, 3, 20, None, None)
    assert caught.value.delay == 120


def test_published_damage_fails_closed(case):
    c = case
    c.rows = [row(1)]
    c.step()
    with c.store.db(True) as db:
        db.execute("DROP TRIGGER immutable_caom_version")
        db.execute("UPDATE caom_versions SET metadata='{}'")
        assert inv.invalid(db) == [f"CAOM TIC {TIC}"]
        with pytest.raises(ValueError):
            inv.current(db, TIC)
    c.now += 60
    result = c.step()
    assert result["action"] == "error" and result["success"] == c.now - 60


def test_no_partial_cursor_on_transaction_interruption(case):
    c = case
    c.step()
    c.now += 2
    with c.store.db(True) as db:
        db.execute("""CREATE TRIGGER power_cut BEFORE INSERT ON caom_history
                      BEGIN SELECT RAISE(ABORT,'fixture'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        c.step()
    with c.store.db(True) as db:
        assert inv.status(db, TIC)["page"] == 2
        assert db.execute("SELECT count(*) FROM caom_versions").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM caom_snapshots").fetchone()[0] == 0
        db.execute("DROP TRIGGER power_cut")
    c.now += inv.LEASE
    assert c.step()["action"] == "complete"
    assert c.requests == [1, 2, 2]
