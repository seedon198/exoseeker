"""Validation campaign tests. Never send archive requests or mutate the input store."""

import json
import logging
import os
import shutil
import sqlite3
import sys
import threading
from contextlib import closing
from pathlib import Path

import pytest
import requests
from fastapi.testclient import TestClient

from exoseeker import api, budgets, campaigns, cli, inventory, pipeline, worker
from exoseeker.backup import required_digests
from exoseeker.store import Store, identity

CONFIG = Path(__file__).resolve().parents[1] / "config/return_campaign.json"
TIC = 100100827
HEADERS = {"Origin": "http://127.0.0.1", "X-ExoSeeker": "review"}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def deny(*args, **kwargs):
        pytest.fail("Unexpected archive request")

    monkeypatch.setattr(requests.Session, "request", deny)
    monkeypatch.setattr(
        worker, "logging_setup", lambda store: logging.getLogger("campaign-test")
    )
    monkeypatch.setattr(worker, "throttle", lambda *args: "")
    monkeypatch.setattr(budgets, "pressure", lambda *args, **kwargs: "")


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "scratch")


@pytest.fixture
def config():
    plan = campaigns.read_plan(CONFIG)
    return plan | {"targets": [dict(tic=TIC, sectors=[29, 30])]}


def action(store, record, change):
    return campaigns.transition(
        store, record["id"], change, "fixture lifecycle", record["revision"]
    )


def active(store, config):
    return action(store, campaigns.register(store, config), "resume")


def summary(store):
    with store.db() as db:
        return campaigns.summary(db)


@pytest.fixture
def archive(monkeypatch):
    # Simulate only CAOM transport. Parse, verify, persist and admit through production code.
    rows = [
        dict(
            obsid=p["obsid"],
            obs_id=p["product"].removesuffix("_lc.fits"),
            target_name=str(TIC),
            sequence_number=p["sector"],
            t_obs_release=p["release_mjd"],
            t_exptime=120,
            dataURL="mast:TESS/product/" + p["product"],
            provenance_name="SPOC",
            obs_collection="TESS",
            dataRights="PUBLIC",
        )
        for p in pipeline.RETURNS
        if p["tic"] == TIC
    ]

    def fetch(tic, page, size, store, budget):
        assert tic == TIC and page == 1 and isinstance(budget, budgets.Budget)
        return dict(
            status="COMPLETE",
            data=rows,
            paging=dict(
                page=page,
                pageSize=size,
                rows=len(rows),
                rowsFiltered=len(rows),
                pagesFiltered=int(bool(rows)),
            ),
        )

    monkeypatch.setattr(inventory, "_fetch", fetch)
    return rows


@pytest.mark.parametrize(
    "patch",
    [
        {"mode": "discovery"},
        {"version": True},
        {"poll_hours": 0},
        {"extra": 123},
        {"name": "../escape"},
        {"budget": {}},
        {"targets": []},
        {"targets": [dict(tic=1, sectors=[29])]},
        {"targets": [dict(tic=TIC, sectors=[2])]},
        {"targets": [dict(tic=TIC, sectors=[30, 29])]},
        {"targets": [dict(tic=TIC, sectors=[29, 29])]},
        {"targets": [dict(tic=TIC, sectors=[29])] * 2},
    ],
)
def test_outside_frozen_inputs_rejected(config, patch):
    with pytest.raises(ValueError):
        campaigns.freeze(config | patch)


def test_untrusted_plan_files_and_cache(tmp_path, store):
    proposal = tmp_path / "proposal.json"
    proposal.write_text('{"mode":"validation","mode":"discovery"}')
    with pytest.raises(ValueError, match="Duplicate"):
        campaigns.read_plan(proposal)
    proposal.write_bytes(b" " * 65537)
    with pytest.raises(ValueError, match="bounded"):
        campaigns.read_plan(proposal)
    link = tmp_path / "plan-link"
    link.symlink_to(CONFIG)
    with pytest.raises(ValueError):
        campaigns.read_plan(link)
    assert campaigns.seed(store, tmp_path) == 0
    (tmp_path / pipeline.RETURNS[0]["product"]).write_bytes(b"bad")
    with pytest.raises(ValueError, match="Damaged"):
        campaigns.seed(store, tmp_path)
    assert not list(store.objects.iterdir())


def test_freeze_audited_transitions_and_duplicate_registration(store, config):
    paused = campaigns.register(store, config)
    assert paused["id"] == identity(campaigns.freeze(config))
    assert paused["state"] == "paused" and campaigns.register(store, config) == paused
    assert campaigns.tick(store, True) == ({}, False)
    with pytest.raises(ValueError, match="different inputs"):
        campaigns.register(store, config | {"poll_hours": 2})
    running = action(store, paused, "resume")
    assert campaigns.register(store, config) == running
    with pytest.raises(ValueError, match="stale"):
        action(store, paused, "retire")
    with pytest.raises(ValueError, match="reason"):
        campaigns.transition(store, running["id"], "pause", "  ", running["revision"])
    stopped = action(store, running, "pause")
    retired = action(store, stopped, "retire")
    with pytest.raises(ValueError, match="transition"):
        action(store, retired, "resume")
    assert [h["state"] for h in summary(store)[0]["history"]] == [
        "retired",
        "paused",
        "active",
        "paused",
    ]
    for sql in ["UPDATE campaigns SET version=2", "DELETE FROM campaign_actions"]:
        with pytest.raises(sqlite3.IntegrityError), store.db(True) as db:
            db.execute(sql)
    assert campaigns.register(store, config | {"version": 2})["id"] != paused["id"]
    assert not store.verify()


def test_first_admission_then_block_until_first_set_complete(store, config, archive):
    running = active(store, config)
    assert campaigns.tick(store, False) == ({}, False)
    assert campaigns.tick(store, True) == ({}, True)
    assert store.setting("budget_request_ns")
    assert not summary(store)[0]["jobs"]
    assert campaigns.tick(store, False) == ({}, True)
    first = summary(store)[0]
    assert first["jobs"] == {"queued": 9}
    target = first["targets"][0]
    assert len(target["runs"]) == 1 and target["available"] == 2
    assert target["runs"][0]["snapshot"] == target["archive"]["latest"]
    assert campaigns.tick(Store(store.root), False) == ({}, False)
    with store.db() as db:
        manifest = json.loads(db.execute("SELECT manifest FROM runs").fetchone()[0])
    assert [p["sector"] for p in manifest["products"]] == [29]
    paused = action(store, running, "pause")
    assert store.claim() is None
    assert worker.run(store, threading.Event()) == 0
    assert summary(store)[0]["jobs"] == {"queued": 9}
    action(store, paused, "resume")
    job = store.claim()
    assert job["stage"] == "download" and job["tic"] == TIC
    assert campaigns.job_budget(store, job["id"]) == budgets.Budget.from_dict(
        config["budget"]
    )
    assert not store.verify()


@pytest.mark.parametrize(
    "change",
    [
        {"obsid": 1},
        {"t_obs_release": 59158.25},
        {"dataRights": "RESTRICTED"},
    ],
)
def test_never_substitute_a_changed_release(store, config, archive, change):
    next(r for r in archive if r["sequence_number"] == 29).update(change)
    active(store, config)
    assert campaigns.tick(store, True) == ({}, True)
    assert campaigns.tick(store, False) == ({}, False)
    plan = summary(store)[0]
    assert not plan["jobs"] and "Missing" in plan["targets"][0]["detail"]


def test_worker_defers_before_poll_and_claim(store, config, archive, monkeypatch):
    plan = active(store, config)

    def throttled(store, policy, *, incoming_bytes):
        assert incoming_bytes == 32 * budgets.MIB
        return "cpu pressure"

    with monkeypatch.context() as m:
        m.setattr(budgets, "pressure", throttled)
        assert campaigns.tick(store, True) == ({plan["id"]: "cpu pressure"}, False)
        assert not store.setting("budget_request_ns")
    assert campaigns.tick(store, True) == ({}, True)
    assert campaigns.tick(store, False) == ({}, True)
    assert not summary(store)[0]["limited"]
    monkeypatch.setattr(budgets, "pressure", throttled)
    worker.run(store, threading.Event())
    assert summary(store)[0]["jobs"] == {"queued": 9}
    with store.db() as db:
        assert db.execute("SELECT count(*) FROM attempts").fetchone()[0] == 0


def test_scheduler_failure_does_not_fall_back_to_unbudgeted_jobs(
    store, config, archive, monkeypatch
):
    active(store, config)
    campaigns.tick(store, True)
    campaigns.tick(store, False)

    def fail(*args):
        raise ValueError("offline fault")

    monkeypatch.setattr(campaigns, "tick", fail)
    worker.run(store, threading.Event())
    assert summary(store)[0]["jobs"] == {"queued": 9}
    with store.db() as db:
        assert (
            db.execute(
                "SELECT detail FROM events WHERE action='campaign scheduler error'"
            ).fetchone()[0]
            == "offline fault"
        )


def test_shared_graph_and_budgets_across_versions(store, config, archive):
    first = active(store, config)
    campaigns.tick(store, True)
    campaigns.tick(store, False)
    second_budget = config["budget"] | dict(
        cpu_percent=95, reserve_mb=2048, bytes_per_second=65536
    )
    second = active(store, config | dict(version=2, budget=second_budget))
    assert campaigns.tick(store, False) == ({}, True)
    with store.db() as db:
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 9
        assert db.execute("SELECT count(*) FROM campaign_jobs").fetchone()[0] == 18
        job = db.execute("SELECT id FROM jobs WHERE stage='download'").fetchone()[0]
    assert campaigns.job_budget(store, job) == budgets.Budget.from_dict(
        second_budget | dict(cpu_percent=config["budget"]["cpu_percent"])
    )
    action(store, first, "pause")
    assert campaigns.job_budget(store, job) == budgets.Budget.from_dict(second_budget)
    assert store.claim({second["id"]: "cpu pressure"}) is None
    assert store.claim()["id"] == job


def test_release_admission_rolls_back_partial_graph(
    store, config, archive, monkeypatch
):
    active(store, config)
    campaigns.tick(store, True)
    stage = pipeline.stage_graph

    def fail(*args):
        stage(*args)
        raise OSError("disk offline")

    with monkeypatch.context() as m:
        m.setattr(pipeline, "stage_graph", fail)
        with pytest.raises(OSError, match="disk offline"):
            campaigns.tick(store, False)
    with store.db() as db:
        assert db.execute("SELECT count(*) FROM jobs").fetchone()[0] == 0
        assert db.execute("SELECT next_step FROM campaign_targets").fetchone()[0] == 0
    assert campaigns.tick(store, False) == ({}, True)
    assert summary(store)[0]["jobs"] == {"queued": 9}


def test_stale_inventory_and_changed_packaged_control_block_admission(
    store, config, archive, monkeypatch
):
    active(store, config)
    campaigns.tick(store, True)
    with store.db(True) as db:
        db.execute("UPDATE caom_cursors SET success=success-86401")
    assert campaigns.tick(store, False) == ({}, False)
    with store.db(True) as db:
        db.execute("UPDATE caom_cursors SET success=success+86401")
    monkeypatch.setattr(pipeline, "RETURNS", [])
    with pytest.raises(ValueError, match="Control changed"):
        campaigns.tick(store, False)
    assert not summary(store)[0]["jobs"]


def test_api_edit_conflicts_confirmation_and_retry(store, config, archive):
    plan = campaigns.register(store, config)
    path = "/api/campaigns/" + plan["id"] + "/"
    body = dict(revision=plan["revision"], reason=" bounded test ")
    with TestClient(api.create_app(store), base_url="http://127.0.0.1") as client:
        assert client.post(path + "resume", json=body).status_code == 403

        def post(action, **changes):
            return client.post(path + action, json=body | changes, headers=HEADERS)

        assert post("resume", revision=True).status_code == 422
        assert post("resume", reason=" ").status_code == 422
        result = post("resume")
        assert result.status_code == 200
        assert post("pause").status_code == 409
        campaigns.tick(store, True)
        campaigns.tick(store, False)
        job = store.claim()
        store.fail(job, ValueError("test"), True)
        retry = "/api/jobs/" + job["id"] + "/retry"
        assert client.post(retry, headers=HEADERS).json() == dict(queued=job["id"])
        assert client.post(retry, headers=HEADERS).status_code == 409
        body["revision"] = result.json()["revision"]
        assert post("retire").status_code == 422
        assert post("retire", confirm="retire").json()["state"] == "retired"
        status = client.get("/api/status").json()
        assert status["campaigns"][0]["state"] == "retired"
        assert status["campaign_error"] is None and store.claim() is None


def test_cli(tmp_path, monkeypatch, capsys):
    def call(*args):
        monkeypatch.setattr(
            sys,
            "argv",
            ["exoseeker", "--root", str(tmp_path), "campaign", *map(str, args)],
        )
        prior = os.umask(0o077)
        try:
            cli.main()
        finally:
            os.umask(prior)
        return json.loads(capsys.readouterr().out)

    frozen = call("check", CONFIG)
    assert call("list") == []
    paused = call("register", CONFIG)
    key = identity(frozen)
    assert paused["id"] == key and call("list")[0]["plan"] == frozen
    started = call("resume", key, "--revision", paused["revision"], "--reason", "test")
    args = ["retire", key, "--revision", started["revision"], "--reason", "test"]
    with pytest.raises(SystemExit) as exc:
        call(*args)
    assert exc.value.code == 2
    assert call(*args, "--confirm-retire")["state"] == "retired"


@pytest.mark.skipif(
    not os.getenv("EXOSEEKER_RETURN_STORE"),
    reason="requires quiescent return-visit store",
)
def test_completed_campaign_private_backup(tmp_path):
    source = Path(os.environ["EXOSEEKER_RETURN_STORE"]).resolve()
    assert not (source / "state.sqlite-wal").exists(), (
        "Use an inactive checkpointed source"
    )
    # Immutable read-only SQLite connection. All writes go to a disposable backup.
    uri = (source / "state.sqlite").as_uri() + "?immutable=1"
    with (
        closing(sqlite3.connect(uri, uri=True)) as original,
        closing(sqlite3.connect(tmp_path / "state.sqlite")) as copy,
    ):
        original.backup(copy)
        objects = required_digests(copy)
    store = Store(tmp_path)
    for key in objects:
        shutil.copyfile(source / "objects" / key, store.artifact(key))
    assert not store.verify()
    key = identity(campaigns.freeze(campaigns.read_plan(CONFIG)))
    (record,) = [r for r in summary(store) if r["id"] == key]
    assert record["jobs"] == {"completed": 36}
    assert sorted(len(t["runs"]) for t in record["targets"]) == [1, 1, 2]
    assert all(
        r["state"] == "completed" and r["outcome"]
        for t in record["targets"]
        for r in t["runs"]
    )
    # The first WASP-18 sector is shared by the one-sector and two-sector runs.
    with store.db() as db:
        shared = db.execute(
            """SELECT stage FROM jobs JOIN campaign_jobs ON id=job
            WHERE campaign=? GROUP BY job HAVING count(*)=2 ORDER BY stage""",
            (key,),
        )
        assert [row[0] for row in shared] == ["download", "preprocess", "validate"]

    cache = tmp_path / "control-cache"
    cache.mkdir()
    for item in pipeline.RETURNS:
        shutil.copyfile(store.artifact(item["sha256"]), cache / item["product"])
    fresh = Store(tmp_path / "empty-store")
    assert campaigns.seed(fresh, cache) == campaigns.seed(fresh, cache) == 4
    assert len(list(fresh.objects.iterdir())) == 4

    def attempts():
        with store.db() as db:
            return [
                tuple(row)
                for row in db.execute(
                    "SELECT job,outcome,digest FROM attempts ORDER BY started"
                )
            ]

    before = attempts()
    assert campaigns.register(store, campaigns.read_plan(CONFIG))["id"] == record["id"]
    assert worker.run(store, threading.Event()) == 0
    assert attempts() == before and not store.verify()
    after = {r["id"]: r["jobs"] for r in api.status(store)["campaigns"]}
    assert after[key] == {"completed": 36}


def test_audit_membership_cursor_and_inflight_limit(store, config, archive):
    c = active(store, config)
    campaigns.tick(store, True)
    campaigns.tick(store, False)
    job = store.claim()
    action(store, c, "pause")
    assert campaigns.job_budget(store, job["id"]) == budgets.Budget.from_dict(
        config["budget"]
    )
    assert not store.verify()
    for sql in (
        "DELETE FROM campaign_jobs",
        "UPDATE campaign_jobs SET job=job",
        "UPDATE campaign_targets SET priority=0",
    ):
        with pytest.raises(sqlite3.IntegrityError), store.db(True) as db:
            db.execute(sql)
    with store.db(True) as db:
        db.execute("UPDATE campaign_targets SET next_step=0")
    assert store.verify() == ["campaign " + c["id"]]
    with store.db(True) as db:
        db.execute("UPDATE campaign_targets SET next_step=1")
        db.execute("DROP TRIGGER keep_campaign_jobs")
        db.execute("DELETE FROM campaign_jobs WHERE job=?", (job["id"],))
    assert store.verify() == ["campaign " + c["id"]]
    assert api.status(store)["campaign_error"]
