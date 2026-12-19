"""Unit data are in temporary stores. Real integrations copy only verified curves."""

import json
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from exoseeker import associations as links
from exoseeker.backup import backup, required_digests, restore
from exoseeker.pipeline import schedule
from exoseeker.store import Store, identity, sha


def fixture_detection(period=1.0, offset=0.0, count=25, tic=100100827):
    return dict(
        tic=tic,
        algorithm="BLS",
        period_d=period,
        epoch_bjd_tdb=2457001 + offset,
        duration_h=2,
        depth_percent=1.0,
        sectors=[2],
        events=count,
        centers=[1 + offset + j * period for j in range(count)],
        flags=[],
        curve=identity(["test", period, offset, count, tic]),
    )


def place(store, signal):
    key = identity(signal)
    run = schedule(store, signal["tic"], [2])
    with store.db(True) as db:
        links._associate(db, key, signal)
        db.execute(
            "INSERT INTO signal_origins VALUES(?,?,?)",
            (run, identity(["test", key]), key),
        )
    return key


def snapshot(store):
    with store.db() as db:
        return links.summary(db)


@pytest.mark.parametrize(
    "other,label",
    [
        (fixture_detection(1.0001), "consistent"),
        (fixture_detection(0.5), "possible harmonic"),
        (fixture_detection(1.5), "possible harmonic"),
        (fixture_detection(3.0), "possible harmonic"),
        (fixture_detection(2.5), "partial overlap"),
        (fixture_detection(1.0, 0.5), "uncertain timing"),
        (fixture_detection(1.0, 30), "uncertain timing"),
        (fixture_detection(count=2), "uncertain timing"),
        (fixture_detection(1.0019), "uncertain timing"),
        (fixture_detection() | {"duration_h": 6}, "inconsistent shape"),
        (fixture_detection() | {"depth_percent": 9}, "inconsistent shape"),
        (fixture_detection(2.123456, count=2), "different"),
    ],
)
def test_symmetric_comparisons(other, label):
    a = fixture_detection()
    assert links.compare(a, other)[0] == label
    assert links.compare(a, other) == links.compare(other, a)


def test_same_period_requires_same_tic():
    with pytest.raises(ValueError):
        links.compare(fixture_detection(), fixture_detection(tic=8989778))


def test_separate_ambiguous_chains_and_harmonics(tmp_path):
    store = Store(tmp_path / "test")
    place(store, fixture_detection())
    place(store, fixture_detection(offset=0.03))
    assert len(snapshot(store)["groups"]) == 1
    # Third agrees with the second alone. Transitive clustering would group all.
    place(store, fixture_detection(offset=0.06))
    assert len(snapshot(store)["groups"]) == 2
    # Fourth could join either group. Ambiguity must survive reconciliation.
    place(store, fixture_detection(offset=0.032))
    place(store, fixture_detection(0.5))
    view = snapshot(store)
    assert len(view["groups"]) == 4
    assert all(g["priority"] == "high" for g in view["groups"])
    assert {r["kind"] for r in view["relations"]} >= {
        "possible harmonic",
        "uncertain timing",
        "consistent but separate",
    }
    assert links.sync(store)["linked"] == 0
    assert snapshot(store) == view


def test_manual_edits_are_atomic_and_reversible(tmp_path):
    store = Store(tmp_path / "test")
    x = place(store, fixture_detection())
    y = place(store, fixture_detection(offset=0.01))
    g = snapshot(store)["groups"][0]["id"]
    for selected, reason in [
        ([y], "   "),
        ([x, x], "duplicate"),
        ([], "none"),
        ([x, y], "all"),
        (["unknown"], "other"),
    ]:
        with pytest.raises(ValueError):
            links.split(store, g, selected, reason)
    before = snapshot(store)
    assert before["revision"] == 2
    g2 = links.split(store, g, [y], "depth disagreement", revision=before["revision"])
    with pytest.raises(ValueError, match="Stale revision"):
        links.merge(store, g, g2, "old view", revision=before["revision"])
    assert all(v["manual"] for v in snapshot(store)["groups"])
    assert links.merge(store, g, g2, "shared events", revision=3) == g
    with pytest.raises(ValueError):
        links.merge(store, g, g2, "no such active group")
    assert links.split(store, g, [y], "reopen") == g2
    view = snapshot(store)
    event = view["history"][-1]
    assert event["src"] == g and event["dst"] == g2
    assert event["detections"] == [y] and event["reason"] == "reopen"
    assert view["revision"] == 5
    with store.db(True) as db:
        for table in ["signal_actions", "signal_membership"]:
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(f"DELETE FROM {table}")
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(f"UPDATE {table} SET rowid=rowid")
        assert links.summary(db) == view
        assert db.in_transaction
    assert snapshot(Store(store.root)) == view


def test_host_guard_and_contradictory_manual_merge(tmp_path):
    store = Store(tmp_path / "test")
    place(store, fixture_detection())
    other = place(store, fixture_detection(2))
    place(store, fixture_detection(tic=8989778))
    view = snapshot(store)
    x, y, z = [g["id"] for g in view["groups"]]
    with pytest.raises(ValueError, match="same TIC"):
        links.merge(store, x, z, "bad host")
    assert snapshot(store) == view
    links.merge(store, x, y, "inspect potential binary alias jointly")
    g = snapshot(store)["groups"][0]
    assert other in [d["id"] for d in g["detections"]]
    assert "Manual grouping includes discordant detections" in g["reasons"]


@pytest.fixture
def scratch(tmp_path):
    if not os.getenv("EXOSEEKER_TEST_DATA"):
        pytest.skip("Requires real control store")
    original = Path(os.environ["EXOSEEKER_TEST_DATA"]).resolve()
    root = tmp_path / "scratch"
    root.mkdir()
    # Opening the original with Store could migrate a live database.
    uri = (original / "state.sqlite").as_uri() + "?mode=ro"
    with (
        closing(sqlite3.connect(uri, uri=True)) as src,
        closing(sqlite3.connect(root / "state.sqlite")) as dest,
    ):
        src.backup(dest)
    s = Store(root)
    with s.db() as db:
        artifacts = required_digests(db)
        if (
            db.execute(
                "SELECT count(*) FROM analysis_evidence WHERE algorithm='TLS'"
            ).fetchone()[0]
            < 5
        ):
            pytest.skip("Requires five attached TLS controls")
    for digest in artifacts:
        p = s.artifact(digest)
        shutil.copyfile(original / "objects" / digest, p)
        assert sha(p) == digest
    return s


def original_groups(view):
    # Queue priority may put a later single-algorithm visit first.
    return [g for g in view["groups"] if g["sectors"] in ([2], [2, 3])]


def test_association_on_real_controls(scratch, tmp_path):
    with scratch.db() as db:
        attempts = db.execute("SELECT count(*) FROM attempts").fetchone()[0]
    counts = links.sync(scratch)
    view = snapshot(scratch)
    assert counts["detections"] == sum(len(g["detections"]) for g in view["groups"])
    groups = original_groups(view)
    ids = {d["id"] for g in groups for d in g["detections"]}
    assert len(ids) == 10
    assert len(groups) == 4
    assert {g["tic"] for g in groups} == {
        100100827,
        402026209,
        9054370,
        8989778,
    }
    for g in groups:
        assert set(g["algorithms"]) == {"BLS", "TLS"}
        if g["tic"] == 100100827:
            assert len(g["detections"]) == 4
            assert len(g["runs"]) == 2
            assert g["sectors"] == [2, 3]
    assert links.sync(scratch)["added"] == 0
    assert snapshot(scratch) == view
    with scratch.db() as db:
        assert links.invalid_associations(db) == []
    g = groups[0]
    links.split(scratch, g["id"], [g["detections"][0]["id"]], "private split audit")
    edited = snapshot(scratch)
    copy = Store(restore(backup(scratch, tmp_path / "backups"), tmp_path / "restored"))
    assert snapshot(copy) == edited
    with copy.db(True) as db:
        db.execute("UPDATE signal_pairs SET kind='wrong'")
        assert links.invalid_associations(db)
    with scratch.db(True) as db:
        db.execute("UPDATE signal_detections SET record='{}'")
        assert links.invalid_associations(db)
    with scratch.db() as db:
        assert db.execute("SELECT count(*) FROM attempts").fetchone()[0] == attempts
        baseline_pairs = 0
        for first, second, kind, detail in db.execute(
            "SELECT first,second,kind,detail FROM signal_pairs"
        ):
            shared = json.loads(detail)["shared"]
            if first in ids and second in ids:
                assert kind == "consistent" and shared >= 3
                baseline_pairs += 1
            elif not shared:
                assert kind != "consistent"
        assert baseline_pairs == 9


def test_corrupt_source_does_not_block_good_sources(tmp_path, monkeypatch):
    store = Store(tmp_path / "scratch")
    record = fixture_detection()
    run = schedule(store, record["tic"], [2])
    extract = links._extract
    bad = dict(source="0" * 64, payload=b"corrupt", run=run)
    good = dict(source=identity("test-curve"), run=run)
    monkeypatch.setattr(links, "_pending", lambda db: [bad, good])
    monkeypatch.setattr(
        links, "_extract", lambda s, row: record if row is good else extract(s, row)
    )
    with pytest.raises(ValueError, match="1 source"):
        links.sync(store)
    assert len(snapshot(store)["groups"]) == 1
    with store.db() as db:
        assert (
            db.execute("SELECT source FROM signal_origins").fetchone()[0]
            == good["source"]
        )


def test_new_reference_links_existing_detection(tmp_path, monkeypatch):
    store = Store(tmp_path / "scratch")
    r = fixture_detection()
    first = schedule(store, r["tic"], [2])
    second = schedule(store, r["tic"], [2], reference={"snapshot": "unit fixture"})
    rows = [
        dict(source=identity(idx), run=run) for idx, run in enumerate([first, second])
    ]
    monkeypatch.setattr(links, "_pending", lambda db: rows)
    monkeypatch.setattr(links, "_extract", lambda s, row: r)
    assert links.sync(store) == dict(added=1, linked=2, groups=1, detections=1)
    assert snapshot(store)["groups"][0]["runs"] == sorted([first, second])


def test_group_api_integrity_guard(tmp_path):
    from fastapi.testclient import TestClient

    from exoseeker.api import create_app

    store = Store(tmp_path / "test")
    place(store, fixture_detection())
    id2 = place(store, fixture_detection(offset=0.01))
    headers = {"Origin": "http://127.0.0.1", "X-ExoSeeker": "review"}
    with TestClient(create_app(store), base_url=headers["Origin"]) as client:
        observed = client.get("/api/status").json()["signals"]
        assert (
            observed["error"] == "Signal integrity failure" and not observed["groups"]
        )
        assert (
            client.post(
                "/api/groups/split",
                headers=headers,
                json=dict(
                    group=snapshot(store)["groups"][0]["id"],
                    detections=[id2],
                    revision=2,
                    reason="incomplete fixture",
                ),
            ).status_code
            == 409
        )


def test_group_api_revision_and_origin(scratch):
    from fastapi.testclient import TestClient

    from exoseeker.api import create_app

    store = scratch
    links.sync(store)
    headers = {"Origin": "http://127.0.0.1", "X-ExoSeeker": "review"}
    with TestClient(create_app(store), base_url=headers["Origin"]) as client:
        before = client.get("/api/status").json()["signals"]
        selected = original_groups(before)[0]
        group = selected["id"]
        id2 = selected["detections"][-1]["id"]
        data = dict(
            group=group,
            detections=[id2],
            reason="manual split",
            revision=before["revision"],
        )
        endpoint = "/api/groups/split"
        assert client.post(endpoint, json=data).status_code == 403
        assert (
            client.post(
                endpoint, json=data | {"reason": " "}, headers=headers
            ).status_code
            == 422
        )
        secondary = client.post(endpoint, json=data, headers=headers).json()["group"]
        assert client.post(endpoint, json=data, headers=headers).status_code == 409
        current = client.get("/api/status").json()["signals"]
        assert len(current["groups"]) == len(before["groups"]) + 1
        merged = client.post(
            "/api/groups/merge",
            headers=headers,
            json=dict(
                group=group,
                retire=secondary,
                reason="restored",
                revision=current["revision"],
            ),
        )
        assert merged.json() == {"group": group}
        assert snapshot(store)["history"][-1]["reason"] == "restored"
