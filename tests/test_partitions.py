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
