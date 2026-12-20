"""In-memory structural fixtures only. No synthetic input reaches a store."""

import csv
import hashlib
import io
import json
import zipfile

import pytest

from exoseeker import dossier, science


def evidence(result, extra=None):
    def stage(name, config):
        return {
            "spec": {"stage": name, "config": config},
            "environment": {
                "pipeline": "fixture",
                "dependencies": {"astropy": "fixture"},
            },
        }

    provenance = dict(
        report="1" * 64,
        observations=[dict(TICID=0, SECTOR=0, RA_OBJ=0.0, DEC_OBJ=0.0)],
        stages={
            "download": stage(
                "download", dict(name="fixture.fits", sector=0, sha256="2" * 64)
            ),
            "preprocess": stage("preprocess", science.PREP),
            "search": stage("search", science.GRID),
        },
    )
    files = dict.fromkeys(dossier.BASE, b"synthetic test payload")
    files["result.json"] = json.dumps(result)
    files["provenance.json"] = json.dumps(provenance)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for filename, payload in (files | (extra or {})).items():
            archive.writestr(zipfile.ZipInfo(filename), payload)
    return out.getvalue()


@pytest.fixture
def sample():
    result = science.compare(
        dict(
            period_d=1,
            epoch_bjd_tdb=2457000,
            duration_h=2,
            depth_percent=3,
            baseline_d=15,
            points=3,
            formal_depth_error_percent=1,
            white_noise_snr=3,
            sampled_events=[dict(btjd=0, points=3)],
            flags=["few sampled events"],
            odd_even_secondary_percent=[3, None, None],
        ),
        dict(
            name="Synthetic binary test fixture",
            kind="EB",
            period_d=2,
            epoch_bjd_tdb=2457000,
            source="https://example.invalid/fixture",
            snapshot="fixture",
        ),
    )
    report = dict(id="1" * 64, tic=0, sectors=[0], state="completed", **result)
    assessment = dict(
        revision=1,
        evidence_id="3" * 64,
        as_of=0,
        checks=[
            dict(key="catalog", label="Catalog", state="missing", detail="No snapshots")
        ],
        blockers=["Internal test only"],
        windows=[],
    )
    return report, assessment, evidence(result)


def test_byte_replay_and_private_fields(sample):
    report, assessment, payload = sample
    assert dossier.verify(report, payload) is None
    raw = dossier.build(*sample)
    sentinel = "PRIVATE SENTINEL"
    report.update(
        review=sentinel, history=[{"note": sentinel}], host={"note": sentinel}
    )
    assessment.update(
        history=[sentinel], reference=sentinel, note=sentinel, stage=sentinel
    )
    assessment["checks"][0]["note"] = sentinel
    assert raw == dossier.build(report, assessment, payload)
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        assert archive.testzip() is None
        assert archive.read("evidence.zip") == payload
        assert archive.read("diagnostics.png") == b"synthetic test payload"
        assert archive.read("diagnostics.pdf") == b"synthetic test payload"
        manifest = {
            name: digest
            for digest, name in (
                s.split("  ") for s in archive.read("SHA256SUMS").decode().splitlines()
            )
        }
        assert manifest == {
            name: hashlib.sha256(archive.read(name)).hexdigest()
            for name in archive.namelist()
            if name != "SHA256SUMS"
        }
        data = json.loads(archive.read("dossier.json"))
        assert data["assessment"]["as_of_utc"] == "1970-01-01T00:00:00Z"
        assert data["evidence_sha256"] == hashlib.sha256(payload).hexdigest()
        assert data["assessment"]["blockers"] == ["Internal test only"]
        assert data["result"]["nearest_period_ratio"] == 0.5
        for name in ("manuscript.md", "manuscript.html"):
            draft = archive.read(name).decode()
            assert dossier.NOTICE in draft
            assert "No catalog assessment" in draft
            assert "No prospective timing" in draft
            assert "3.000000%, unknown, unknown" in draft
            assert "few sampled events" in draft
            assert "https://example.invalid/fixture" in draft
        assert len(archive.read("windows.csv").splitlines()) == 1
        assert (
            archive.read("sampled_events.csv").splitlines()[1]
            == b"development control,0,3"
        )


def test_escape_and_window_projection(sample):
    report, assessment, payload = sample
    assessment["checks"][0]["detail"] = (
        '<img src="https://example.invalid">\n![x](http://example.invalid)'
    )
    assessment["windows"] = [
        dict(
            cycle=2,
            start_bjd_tdb=2457001.9,
            epoch_bjd_tdb=2457002.0,
            end_bjd_tdb=2457002.1,
            note="PRIVATE SENTINEL",
        )
    ]
    with zipfile.ZipFile(
        io.BytesIO(dossier.build(report, assessment, payload))
    ) as archive:
        assert b"PRIVATE SENTINEL" not in b"".join(
            archive.read(name) for name in archive.namelist()
        )
        page = archive.read("manuscript.html").decode()
        assert page.count("<img ") == 1
        assert "&lt;img" in page
        assert b"![x]" not in archive.read("manuscript.md")
        (row,) = csv.DictReader(io.StringIO(archive.read("windows.csv").decode()))
        assert row["epoch_bjd_tdb"] == "2457002.0"
        assert row["sample"] == "development control"
        assert "omit uncertainty" in page


@pytest.mark.parametrize(
    "change",
    [
        {"tic": 123},
        {"state": "queued"},
        {"sectors": [2]},
        {"id": "f" * 64},
        {"sample": "injection"},
        {"signal": {}},
        {"catalog": {"status": "new"}},
    ],
)
def test_changed_report_rejected(sample, change):
    report, assessment, payload = sample
    with pytest.raises(ValueError):
        dossier.verify(report | change, payload)
    with pytest.raises(ValueError):
        dossier.build(report | change, assessment, payload)


@pytest.mark.parametrize(
    "change",
    [
        {
            "windows": [
                dict(cycle=1, start_bjd_tdb=0, epoch_bjd_tdb="=1+2", end_bjd_tdb=2)
            ]
        },
        {
            "windows": [
                dict(
                    cycle=1, start_bjd_tdb=0, epoch_bjd_tdb=float("nan"), end_bjd_tdb=2
                )
            ]
        },
        {"windows": [dict(cycle=1, start_bjd_tdb=0, epoch_bjd_tdb=3, end_bjd_tdb=2)]},
        {"blockers": [dict(note="private")]},
        {"evidence_id": "invalid"},
        {"revision": True},
    ],
)
def test_invalid_assessment_rejected(sample, change):
    report, assessment, payload = sample
    with pytest.raises(ValueError):
        dossier.build(report, assessment | change, payload)


def test_reject_damaged_wrong_or_extra_evidence(sample):
    report, assessment, payload = sample
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        result = json.loads(archive.read("result.json"))
    for invalid in (
        payload[:-15],
        payload.replace(b"synthetic test payload", b"damagedXX test payload", 1),
        evidence(result, {"private.json": "sensitive"}),
        evidence(result, {"supplement/manifest.json": json.dumps({"run": "2" * 64})}),
    ):
        with pytest.raises(ValueError):
            dossier.verify(report, invalid)
        with pytest.raises(ValueError):
            dossier.build(report, assessment, invalid)


def test_catalog_keeps_disagreement_and_failed_checks_visible(sample):
    report, assessment, payload = sample
    summary = dict(
        status="Conflicting catalog labels",
        checks=[
            {
                "source": "PS",
                "error": None,
                "matches": [{"name": "fixture", "assessment": "ephemeris overlap"}],
            },
            {"source": "TOI", "error": "unavailable", "matches": []},
            {"source": "CTOI", "error": None, "matches": []},
        ],
    )
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        result = json.loads(archive.read("result.json"))
    evidence_bytes = evidence(
        result,
        {
            "supplement/manifest.json": json.dumps({"run": report["id"]}),
            "supplement/catalogs/check.json": json.dumps(
                {"checked": 0, "summary": summary}
            ),
        },
    )
    with pytest.raises(ValueError, match="Catalog changed"):
        dossier.verify(report, evidence_bytes)
    report["catalog"] = dict(summary, checked=0)
    with zipfile.ZipFile(
        io.BytesIO(dossier.build(report, assessment, evidence_bytes))
    ) as archive:
        draft = archive.read("manuscript.md").decode()
        assert "Conflicting catalog labels" in draft
        assert "PS — fixture (ephemeris overlap)" in draft
        assert "TOI — unavailable" in draft
        assert "CTOI — no match under the saved criteria" in draft
