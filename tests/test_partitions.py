"""Offline partition guard. Fixtures stay in memory or pytest scratch space."""

import hashlib
import json
import shutil

import pytest

from experiments import partitions as p


@pytest.fixture
def proposal():
    return p.load(p.ROOT / "config/validation_splits.json")


def group(*tics, dr3=(), names=()):
    return dict(tics=list(tics), gaia_dr3=list(dr3), aliases=list(names))


def test_retired_manifests_and_empty_proposal(proposal):
    report = p.validate(proposal)
    retired = report["reserved"]
    assert report["state"] == "draft" and not any(report["groups"].values())
    assert len(retired["controls"]) == 4
    assert len(retired["pilot"]) == 12
    assert retired["multi"] == [259377017]
    assert retired["single"] == [298663873]
    assert retired["variable"] == [50745582]
    assert retired["instrumental"] == [387527558]
    assert retired["pilot_catalog_exclusion"] == [25155310]
    with pytest.raises(ValueError, match="Expected frozen"):
        p.validate(proposal, require_frozen=True)
    for role in ("calibration", "evaluation"):
        for hosts in retired.values():
            for tic in hosts:
                proposal[role] = [group(tic)]
                with pytest.raises(ValueError, match="reserved TIC"):
                    p.validate(proposal)
        proposal[role] = []


@pytest.mark.parametrize(
    "key",
    [
        {"names": ["wasp 18B"]},
        {"names": ["TOI 185.02"]},
        {"names": ["TOI 01646.01"]},
        {"names": ["TOI-2180"]},
        {"names": ["TOI-270 d"]},
        {"names": ["hd 15337"]},
        {"names": ["L98-59"]},
        {"dr3": ["5068777809824976256"]},
        {"dr3": ["4781196115469953024"]},
        {"dr3": ["2435808861325313920"]},
    ],
)
def test_cross_identifiers(proposal, key):
    proposal["evaluation"] = [group(1, **key)]
    with pytest.raises(ValueError, match="overlaps"):
        p.validate(proposal)


@pytest.mark.parametrize(
    "row",
    [
        group(1, 2),
        group(2, names=["unit test"]),
        group(2, dr3=["1234"]),
    ],
)
def test_shared_identifiers_and_linked_hosts(proposal, row):
    proposal["development"] = [group(1, names=["Unit-Test"], dr3=["1234"])]
    proposal["calibration"] = [row]
    with pytest.raises(ValueError, match="overlaps development"):
        p.validate(proposal)
    proposal["development"] = []
    proposal["evaluation"] = [row]
    with pytest.raises(ValueError, match="overlaps calibration"):
        p.validate(proposal)


@pytest.mark.parametrize(
    "bad",
    [
        group(),
        group(True),
        group("100100827"),
        group(1, dr3=[5068777809824976256]),
        group(1, names=["TIC 8989778"]),
        group(1, names=["Gaia DR3 4955371367334610048"]),
        {"tics": [1], "aliases": [], "gaia": []},
    ],
)
def test_malformed_identifier(proposal, bad):
    proposal["evaluation"] = [bad]
    with pytest.raises(ValueError):
        p.validate(proposal)


def test_require_frozen_protocol_and_history(proposal):
    protocol = b"software test only"
    proposal.update(
        state="frozen",
        seed=0,
        protocol_sha256=hashlib.sha256(protocol).hexdigest(),
        history_sha256=p.history()[2],
    )
    with pytest.raises(ValueError, match="nonempty"):
        p.validate(proposal, protocol=protocol)
    proposal.update(calibration=[group(1)], evaluation=[group(2)])
    report = p.validate(proposal, protocol=protocol, require_frozen=True)
    assert report["state"] == "frozen" and report["tic_only_groups"] == 2
    with pytest.raises(ValueError, match="Protocol"):
        p.validate(proposal, protocol=b"changed")
    proposal["history_sha256"] = None
    with pytest.raises(ValueError, match="history"):
        p.validate(proposal, protocol=protocol)


def test_manifest_change_and_duplicate_json(tmp_path, proposal):
    for name in p.PINS:
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p.ROOT / name, file)
    file = tmp_path / "config/pilot.json"
    file.write_text(json.dumps({}))
    with pytest.raises(ValueError, match="Changed manifest"):
        p.validate(proposal, root=tmp_path)
    file.write_text('{"evaluation":[],"evaluation":[]}')
    with pytest.raises(ValueError, match="Duplicate JSON field"):
        p.load(file)


def test_opened_cohorts_retired_and_old_protocol_unchanged():
    from scripts import next_partition as later

    before = p.history()
    old = p.load(p.ROOT / "config/prospective_splits.json")
    protocol = (p.ROOT / "config/prospective.json").read_bytes()
    assert p.validate(old, protocol=protocol, require_frozen=True)["state"] == "frozen"
    plan = later.template()
    report = later.validate(plan)
    assert report["history_sha256"] != before[2]
    assert sum(map(len, report["reserved"].values())) == 57
    assert len(report["reserved"]["blind_calibration"]) == 8
    assert len(report["reserved"]["blind_evaluation"]) == 16
    assert len(report["reserved"]["prospective_calibration"]) == 4
    assert len(report["reserved"]["prospective_evaluation"]) == 8
    with pytest.raises(ValueError, match="v2"):
        later.validate(old, protocol=protocol, require_frozen=True)
    for part in p.PARTS:
        for role in ("calibration", "evaluation"):
            for row in old[role]:
                with pytest.raises(ValueError, match=f"prospective_{role}"):
                    later.validate(plan | {part: [group(*row["tics"])]})
    assert p.history() == before


def test_new_and_original_exclusions_and_frozen_v2():
    from scripts import next_partition as later

    plan = later.template()
    for row in (
        group(1, names=["TOI 0189.02"]),
        group(1, names=["WASP 121"]),
        group(1, dr3=["4675352109659600000"]),
        group(9054370),
    ):
        with pytest.raises(ValueError, match="overlaps"):
            later.validate(plan | dict(calibration=[row]))
    with pytest.raises(ValueError, match="Stale"):
        later.validate(plan | dict(history_sha256=p.history()[2]))
    with pytest.raises(ValueError, match="Expected frozen"):
        later.validate(plan, require_frozen=True)
    raw = b"temporary software test"
    proposal = plan | dict(
        state="frozen",
        seed=42,
        calibration=[group(1)],
        evaluation=[group(2)],
        protocol_sha256=hashlib.sha256(raw).hexdigest(),
    )
    assert (
        later.validate(proposal, protocol=raw, require_frozen=True)["state"] == "frozen"
    )
    with pytest.raises(ValueError, match="Protocol"):
        later.validate(proposal, protocol=b"modified", require_frozen=True)


def test_appending_or_altering_opened_plan(tmp_path, monkeypatch):
    from scripts import next_partition as later

    frozen = [
        f"config/{name}{suffix}.json"
        for name, _ in later.OPENED
        for suffix in ("_splits", "")
    ]
    for name in [*p.PINS, *frozen]:
        file = tmp_path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(p.ROOT / name, file)
    raw = b"software test"
    props = later.template() | dict(
        state="frozen",
        seed=42,
        calibration=[group(1)],
        evaluation=[group(2)],
        protocol_sha256=hashlib.sha256(raw).hexdigest(),
    )
    encoded = json.dumps(props).encode()
    (tmp_path / "config/test.json").write_bytes(raw)
    (tmp_path / "config/test_splits.json").write_bytes(encoded)
    monkeypatch.setattr(
        later, "OPENED", (*later.OPENED, ("test", hashlib.sha256(encoded).hexdigest()))
    )
    seen, reserved, digest = later.history(tmp_path)
    assert seen["tic:1"] == "test_calibration" and reserved["test_evaluation"] == [2]
    assert digest != props["history_sha256"]
    (tmp_path / "config/prospective_splits.json").write_text("{}")
    with pytest.raises(ValueError, match="Changed manifest"):
        later.history(tmp_path)


def test_all_shape_controls_and_alternative_ids_retired():
    from scripts import next_partition as later

    new = later.template()
    original = p.load(p.ROOT / "config/blind_splits.json")
    protocol = (p.ROOT / "config/blind.json").read_bytes()
    with pytest.raises(ValueError, match="Stale partition history"):
        later.validate(original, protocol=protocol, require_frozen=True)
    for role in ("calibration", "evaluation"):
        for row in original[role]:
            for target in [group(*row["tics"]), group(1, names=row["aliases"])]:
                with pytest.raises(ValueError, match=f"blind_{role}"):
                    later.validate(new | dict(evaluation=[target]))
            if row["gaia_dr3"]:
                with pytest.raises(ValueError, match=f"blind_{role}"):
                    later.validate(
                        new | dict(calibration=[group(1, dr3=row["gaia_dr3"])])
                    )
