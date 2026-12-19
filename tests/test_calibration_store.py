"""Storage fixtures only. No light curve access or scientific trial execution."""

import hashlib
import json
import sqlite3
from pathlib import Path

import pytest

from exoseeker import calibration_store as cs
from exoseeker.backup import backup, restore
from exoseeker.store import Store, encode, identity

ROOT = Path(__file__).resolve().parents[1]


def write(path, obj, signed=False):
    if signed:
        obj = obj | {"sha256": identity(obj)}
    path.write_text(encode(obj))
    return obj


@pytest.fixture
def example(tmp_path, monkeypatch):
    # Shorten only the phase boundaries for this private schema fixture.
    for k, v in dict(FREEZE=2, INJECT=4, TOTAL=6).items():
        monkeypatch.setattr(cs, k, v)
    output = tmp_path / "output"
    design = json.loads((ROOT / "experiments/calibration/design.json").read_bytes())
    config = json.loads((ROOT / "config/paired_trials.json").read_bytes())
    recipe = dict(
        label=cs.LABEL,
        schema=cs.SCHEMA,
        design=design,
        config=config,
        fixture=True,
        inputs=[
            dict(TICID=t, sha256=h)
            for t in cs.HOSTS
            for h in config["products"][str(t)]
        ],
        sources={
            "calibration/design.json": "c41b80bfbf23c1e6585e85972f96bc4bdf3ffb23f438216f01173bd38ad93623",
            "paired_trials.json": design["parent_design"],
        },
    )
    key = identity(recipe)
    folder = output / key
    trials = folder / "trials"
    trials.mkdir(parents=True)
    write(folder / "recipe.json", recipe)
    base = dict(schema=cs.SCHEMA, label=cs.LABEL, recipe=key)
    frozen = baseline = thresholds = None
    prefix = hashlib.sha256()
    records = []
    results = []
    heads = []
    for n in range(7):
        if n == 5:
            baseline = write(
                folder / "baseline.json", base | dict(freeze_sha256=frozen), True
            )["sha256"]
        if n:
            i = n - 1
            tic = cs.HOSTS[i % 2]
            stage = cs._phase(i)
            case = dict(stage=stage, tic=tic, seed=[2026121947, tic, i // 2, 0])
            data = dict(
                case=case,
                masked=dict(trigger=True, recovered=False),
                subtracted=dict(trigger=False, recovered=True),
            )
            obj = base | dict(
                index=i,
                stage=stage,
                completed=str(i),
                data=data,
                freeze_sha256=frozen if i >= 2 else None,
                baseline_sha256=baseline,
            )
            results.append(data)
            digest = identity(obj)
            path = trials / f"{i:04d}-{digest}.json"
            write(path, obj)
            records.append(path)
            prefix.update(bytes.fromhex(digest))
        if n == 2:
            thresholds = {"fixture": 5}
            frozen = write(
                folder / "freeze.json",
                base
                | dict(
                    prefix_sha256=prefix.hexdigest(), completed=n, thresholds=thresholds
                ),
                True,
            )["sha256"]
        evaluation = min(2, max(0, n - 2))
        injected = max(0, n - 4)
        head = base | dict(
            prefix_sha256=prefix.hexdigest(),
            total=6,
            completed=n,
            stage=cs._phase(n),
            updated=str(n - 1) if n else None,
            calibration=min(n, 2),
            evaluation=evaluation,
            injections=injected,
            triggers=dict(masked=evaluation, subtracted=0),
            masked=0,
            subtracted=injected,
            thresholds=thresholds,
            freeze_sha256=frozen,
            baseline_sha256=baseline,
        )
        heads.append(head | dict(sha256=identity(head)))
    write(
        folder / "final.json",
        base
        | dict(
            summary=heads[-1],
            completed=6,
            results_sha256=identity(results),
            analysis=dict(
                pooled=dict(n=2, masked=0, subtracted=2),
                hosts={str(t): {} for t in cs.HOSTS},
                cells=[dict(n=2, masked=0, subtracted=2)],
            ),
            prefix_sha256=prefix.hexdigest(),
            freeze_sha256=frozen,
            baseline_sha256=baseline,
        ),
        True,
    )
    return Store(tmp_path / "scratch"), output, records, heads


def test_read_only_final_result(example):
    s, out, _, heads = example
    key = heads[0]["recipe"]
    for head in heads:
        write(out / "summary.json", head)
        cs.mirror(s, out)
        with s.db() as db:
            db.execute("PRAGMA query_only=ON")
            if head != heads[-1]:
                with pytest.raises(KeyError):
                    cs.final_result(db, key)
                continue
            expected = json.loads((out / key / "final.json").read_bytes())
            assert cs.final_result(db, key) == expected
            assert not db.in_transaction
            db.row_factory = None
            db.execute("BEGIN")
            assert cs.final_result(db, key) == expected
            for bad in (None, [], "../unsafe", "A" * 64, "0" * 64):
                with pytest.raises(KeyError):
                    cs.final_result(db, bad)
            assert db.in_transaction and not cs.invalid(db)
    with s.db(True) as db:
        db.execute("DROP TRIGGER keep_calibration_file")
        db.execute("DELETE FROM calibration_files WHERE slot=-1")
        with pytest.raises(KeyError):
            cs.final_result(db, key)


@pytest.mark.parametrize("problem", ("trial", "audit", "summary", "results", "cells"))
def test_final_result_refuses_damaged_snapshot(example, problem):
    s, out, _, heads = example
    key = heads[0]["recipe"]
    write(out / "summary.json", heads[2])
    cs.mirror(s, out)
    write(out / "summary.json", heads[-1])
    cs.mirror(s, out)
    with s.db(True) as db:
        db.execute("DROP TRIGGER immutable_calibration_file")
        if problem == "trial":
            db.execute("UPDATE calibration_files SET payload=x'ff' WHERE slot=1")
        elif problem == "audit":
            db.execute("DROP TRIGGER immutable_calibration_history")
            db.execute("UPDATE calibration_log SET prefix=digest WHERE completed=2")
        else:
            # Recompute both checksums. Detect inconsistencies across records.
            report = json.loads((out / key / "final.json").read_bytes())
            del report["sha256"]
            if problem == "summary":
                report["summary"] = heads[2]
            elif problem == "results":
                report["results_sha256"] = "0" * 64
            else:
                report["analysis"]["cells"][0]["masked"] = 2
            report["sha256"] = identity(report)
            db.execute(
                "UPDATE calibration_files SET payload=?, digest=? WHERE slot=-1",
                (encode(report).encode(), identity(report)),
            )
        with pytest.raises(ValueError):
            cs.final_result(db, key)
        assert cs.invalid(db)


def test_incremental_and_unchanged_summary_only(example, monkeypatch):
    s, out, rows, heads = example
    assert cs.mirror(s, out) is None
    assert cs.restore_files(s, out) is None
    # The fixture has all six files. The summary is the commit point.
    called = []
    read = cs._read

    def traced(path, *args):
        called.append(path.name)
        return read(path, *args)

    monkeypatch.setattr(cs, "_read", traced)
    for i, head in enumerate(heads):
        write(out / "summary.json", head)
        called.clear()
        assert cs.mirror(s, out) == head
        assert [r for r in rows if r.name in called] == rows[max(0, i - 1) : i]
        called.clear()
        assert cs.mirror(s, out) == head and called == ["summary.json"]
        with s.db() as db:
            assert cs.latest(db) == head and not cs.invalid(db)
            assert (
                db.execute(
                    "SELECT count(*) FROM calibration_files WHERE slot>=0"
                ).fetchone()[0]
                == i
            )
            assert (
                db.execute("SELECT count(*) FROM calibration_log").fetchone()[0]
                == i + 1
            )
            assert db.execute("SELECT count(*) FROM runs").fetchone()[0] == 0
    write(out / "summary.json", heads[2])
    with pytest.raises(ValueError, match="rollback"):
        cs.mirror(s, out)


def test_missing_and_corrupt_file_rollback(example):
    s, out, rows, heads = example
    write(out / "summary.json", heads[1])
    cs.mirror(s, out)
    write(out / "summary.json", heads[-1])
    before = rows[3].read_bytes()
    rows[3].unlink()
    with pytest.raises(ValueError, match="prefix"):
        cs.mirror(s, out)
    rows[3].write_bytes(before + b" ")
    with pytest.raises(ValueError, match="checksum"):
        cs.mirror(s, out)
    rows[3].write_bytes(before)
    with s.db(True) as db:
        db.execute("""CREATE TRIGGER test_interrupt BEFORE INSERT ON calibration_files WHEN NEW.slot=4
            BEGIN SELECT RAISE(ABORT,'power cut fixture'); END""")
    with pytest.raises(sqlite3.IntegrityError):
        cs.mirror(s, out)
    with s.db(True) as db:
        assert cs.latest(db) == heads[1]
        assert not cs.invalid(db)
        db.execute("DROP TRIGGER test_interrupt")
    assert cs.mirror(s, out) == heads[-1]


def test_recovery_from_snapshot_only(example, tmp_path):
    s, out, rows, heads = example
    write(out / "summary.json", heads[4])
    cs.mirror(s, out)
    saved = backup(s, tmp_path / "copies")
    restored = Store(restore(saved, tmp_path / "store"))
    dest = tmp_path / "recovered"
    assert cs.restore_files(restored, dest) == heads[4]
    assert cs.mirror(restored, dest) == heads[4]
    for path in dest.rglob("*.json"):
        assert path.read_bytes() == (out / path.relative_to(dest)).read_bytes()
    assert len(list(dest.glob("*/trials/*.json"))) == 4
    first, second = [dest / r.relative_to(out) for r in rows[:2]]
    first.unlink()
    second.write_text("private conflict")
    with pytest.raises(ValueError, match="already present"):
        cs.restore_files(restored, dest)
    assert second.read_text() == "private conflict" and not first.exists()
    second.unlink()
    cs.restore_files(restored, dest)
    assert first.read_bytes() == rows[0].read_bytes()
    assert second.read_bytes() == rows[1].read_bytes()
    write(dest / "summary.json", heads[-1])
    with pytest.raises(ValueError, match="differs"):
        cs.restore_files(restored, dest)


def test_reject_untrusted_metadata_and_conflicts(example, monkeypatch):
    s, out, rows, heads = example
    path = out / "summary.json"
    write(path, heads[1] | {"label": "planet"})
    with pytest.raises(ValueError):
        cs.mirror(s, out)
    body = {k: v for k, v in heads[3].items() if k != "sha256"}
    write(path, body | {"masked": 1}, True)
    with pytest.raises(ValueError, match="counters"):
        cs.mirror(s, out)
    write(path, body | {"recipe": "../untrusted"}, True)
    with pytest.raises(ValueError):
        cs.mirror(s, out)
    write(path, heads[3])
    monkeypatch.setattr(cs, "MAX_BYTES", 2)
    with pytest.raises(ValueError, match="limit"):
        cs.mirror(s, out)
    monkeypatch.setattr(cs, "MAX_BYTES", 2**20)
    duplicate = rows[0].with_name("0000-" + "0" * 64 + ".json")
    duplicate.write_bytes(rows[0].read_bytes())
    with pytest.raises(ValueError, match="Conflicting"):
        cs.mirror(s, out)
    duplicate.unlink()
    rows[0].unlink()
    rows[0].symlink_to(rows[1])
    with pytest.raises(ValueError, match="regular"):
        cs.mirror(s, out)
    with s.db() as db:
        assert cs.latest(db) is None


def test_corrupt_history_is_rejected(example, tmp_path):
    s, out, _, heads = example
    write(out / "summary.json", heads[6])
    cs.mirror(s, out)
    with s.db(True) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM calibration_log")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE calibration_files SET payload=x'ff'")
        # Bypass the application trigger only in this damaged scratch copy.
        db.execute("DROP TRIGGER immutable_calibration_file")
        db.execute("UPDATE calibration_files SET payload=x'ff' WHERE slot=1")
    assert s.verify()
    with pytest.raises(ValueError, match="attachment"):
        backup(s, tmp_path / "copies")
    with pytest.raises(ValueError):
        cs.restore_files(s, tmp_path / "recovery")


def test_final_report_http_requires_a_complete_verified_history(example):
    from fastapi.testclient import TestClient

    from exoseeker.api import create_app

    store, out, _, heads = example
    recipe = heads[0]["recipe"]
    path = f"/studies/calibration/{recipe}/final.json"
    with TestClient(create_app(store), base_url="http://127.0.0.1") as client:
        write(out / "summary.json", heads[1])
        cs.mirror(store, out)
        assert client.get(path).status_code == 404
        write(out / "summary.json", heads[-1])
        cs.mirror(store, out)
        result = client.get(path)
        assert result.status_code == 200
        assert result.content == (out / recipe / "final.json").read_bytes()
        assert result.headers["content-disposition"].startswith("attachment")
        with store.db(True) as db:
            db.execute("DROP TRIGGER immutable_calibration_file")
            db.execute("UPDATE calibration_files SET payload=x'ff' WHERE slot=1")
        assert client.get(path).status_code == 503
