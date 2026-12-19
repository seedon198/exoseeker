"""Synthetic unit checks use transient fixtures only. Real replay is opt-in."""

import json
import os
from pathlib import Path

import pytest

from exoseeker.store import encode, identity, sha
from experiments.pilot import fetch
from experiments.pilot.run import measure, run, score, summarize, verify_record, wilson


def test_protocol_excludes_development():
    cfg = fetch.protocol()
    pins = fetch.product_pins()
    assert len(pins) == len(cfg["cases"]) == 12
    assert len({c["tic"] for c in cfg["cases"]}) == 12
    for c in cfg["cases"]:
        assert c["tic"] not in cfg["development_tics"]
        assert f"-s{c['sector']:04d}-{c['tic']:016d}-" in c["product"]
        assert len(pins[c["product"]]) == 64


def test_wilson_support():
    assert wilson(6, 6) == pytest.approx([0.6096657, 1])
    assert wilson(0, 6) == pytest.approx([0, 0.3903343])
    assert wilson(0, 0) is None
    with pytest.raises(ValueError):
        wilson(7, 6)


def evaluate(kind, p, times, flags=()):
    ref = dict(
        tic=10, name="unit", sector=1, kind=kind, period_d=2.0, epoch_bjd_tdb=2457001.0
    )
    signal = dict(
        period_d=p,
        epoch_bjd_tdb=2457001.0,
        duration_h=1,
        depth_percent=1,
        sampled_events=[{"btjd": t} for t in times],
        flags=list(flags),
    )
    return score(ref, signal, fetch.protocol())


def test_alias_guard_and_endpoint_coverage():
    assert evaluate("planet", 2.0, [1, 3, 5])["matched"]
    assert not evaluate("planet", 2.0, [1, 3])["matched"]
    assert not evaluate("planet", 2.003, [1, 3.003, 11.015])["matched"]
    assert not evaluate("planet", 1.0, [1, 2, 3])["matched"]
    alias = evaluate("EB", 1.0, [1, 2, 3])
    assert alias["matched"] and alias["nearest_allowed_ratio"] == 0.5
    assert evaluate("EB", 4.0, [2, 6, 10])["matched"]
    assert not evaluate("EB", 2.0, [1, 3, 5.1])["matched"]


def test_unmatched_binary_never_counts_as_success():
    rows = [
        evaluate("EB", 1.0, [1, 2, 3]),
        evaluate("EB", 2.0, [1, 3, 5], ["deep eclipse"]),
        evaluate("EB", 1.1, [1, 2.1, 3.2], ["deep eclipse"]),
        evaluate("planet", 2.0, [1, 3, 5], ["odd/even mismatch"]),
        evaluate("planet", 1.0, [1, 2, 3]),
    ]
    metrics = summarize(rows)
    assert metrics["planet_recovered"]["n"] == 1
    assert metrics["planet_unflagged"]["n"] == 0
    assert metrics["eb_flagged"]["n"] == 1
    assert metrics["eb_flagged"]["total"] == 3
    assert metrics["eb_unflagged"]["total"] == 2
    assert metrics["eb_unflagged"]["n"] == 1


def test_record_integrity_and_no_overwrite(tmp_path):
    path = tmp_path / "fixture.json"
    data = {"test": "unit", "signal": {}}
    content = encode(data | dict(sha256=identity(data))).encode()
    fetch.publish(path, content)
    assert verify_record(path, {"test": "unit"}) == data
    with pytest.raises(ValueError):
        verify_record(path, {"test": "wrong"})
    with pytest.raises(ValueError):
        fetch.publish(path, b"modified")
    path.write_bytes(content.replace(b"unit", b"bad"))
    with pytest.raises(ValueError):
        verify_record(path, {"test": "bad"})


@pytest.mark.skipif(
    not os.environ.get("EXOSEEKER_PILOT"), reason="requires frozen pilot files"
)
def test_real_pilot_reuse_and_replay(tmp_path):
    folder = Path(os.environ["EXOSEEKER_PILOT"])
    pilot = json.loads((folder / "report.json").read_bytes())
    assert sha(folder / "report.json") == (folder / "report.sha256").read_text().strip()
    # Only write into a private scratch directory.
    for c in pilot["cases"]:
        name = f"result-{c['tic']}.json"
        (tmp_path / name).write_bytes((folder / name).read_bytes())
    assert run(folder, tmp_path) == pilot
    for c in [
        next(c for c in pilot["cases"] if c["kind"] == kind)
        for kind in ["EB", "planet"]
    ]:
        result = json.loads((tmp_path / f"result-{c['tic']}.json").read_bytes())
        assert measure(folder / c["product"]) == result["signal"]


@pytest.mark.skipif(
    not os.environ.get("EXOSEEKER_PILOT"),
    reason="requires original pilot reference tables",
)
def test_frozen_host_selection_and_labels():
    """Derive the twelve labels from the pre-run snapshots, independently of the measurements."""
    import csv

    folder = Path(os.environ["EXOSEEKER_PILOT"])
    cfg = fetch.protocol()

    def table(name):
        path = folder / name
        assert sha(path) == cfg["catalogs"][name]["sha256"]
        with path.open(newline="") as f:
            return list(csv.DictReader(f))

    eligible = sorted(
        [
            row
            for row in table("eb.csv")
            if row["source"] == "Light Curve File (LCF)"
            and row["signal_id"] == "1"
            and "2" in row["sectors"].split(",")
            and 0.6 <= float(row["period"]) <= 6
            and int(row["tess_id"]) not in cfg["development_tics"]
        ],
        key=lambda row: int(row["tess_id"]),
    )
    ps = table("ps.csv")
    conflicts = {
        int(row["tic_id"].split()[1])
        for row in table("ebcheck_PS.csv") + table("ebextra_PS.csv")
    }
    assert conflicts == {25155310}
    toi = {int(r["tid"]): r["tfopwg_disp"] for r in table("ebcheck_TOI.csv")}
    assert toi[9727392] == "FP" and toi[25155310] == "KP"
    selected = [r for r in eligible if int(r["tess_id"]) not in conflicts][:6]
    binaries = [c for c in cfg["cases"] if c["kind"] == "EB"]
    assert len(binaries) == 6
    for row, c in zip(selected, binaries, strict=True):
        assert int(row["tess_id"]) == c["tic"]
        assert float(row["period"]) == c["period_d"]
        assert float(row["bjd0"]) + 2457000 == c["epoch_bjd_tdb"]
    for c in cfg["cases"]:
        if c["kind"] == "planet":
            row = max(
                (
                    r
                    for r in ps
                    if r["tic_id"] == f"TIC {c['tic']}"
                    and r["pl_name"] == c["name"]
                    and r["pl_tsystemref"] == "BJD-TDB"
                    and r["pl_tranmid"]
                    and r["pl_orbper"]
                ),
                key=lambda r: (r["rowupdate"], r["pl_refname"]),
            )
            assert float(row["pl_orbper"]) == c["period_d"]
            assert float(row["pl_tranmid"]) == c["epoch_bjd_tdb"]
            assert c["gaia"] == row["gaia_dr3_id"] and c["source"] in row["pl_refname"]


def test_range_or_redirect_cannot_publish(tmp_path):
    import requests

    class Client:
        def __init__(self, status):
            self.status = status

        def get(self, url, **kwargs):
            assert kwargs["headers"]["Range"] == "bytes=3-"
            assert kwargs["allow_redirects"] is False
            response = requests.Response()
            response.status_code = self.status
            response.headers["Content-Range"] = "bytes 0-1/2"
            response._content_consumed = True
            return response

    case = fetch.protocol()["cases"][0]
    path = tmp_path / case["product"]
    part = path.with_suffix(".part")
    part.write_bytes(b"123")
    with pytest.raises(ValueError, match="partial content"):
        fetch.transfer(Client(206), case, path, None)
    with pytest.raises(OSError, match="HTTP"):
        fetch.transfer(Client(302), case, path, None)
    assert not path.exists() and part.read_bytes() == b"123"
