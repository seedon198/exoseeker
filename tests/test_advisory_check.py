"""Exercise offline fixtures only. No public queries are made from tests."""

import json
from pathlib import Path

import pytest

with pytest.MonkeyPatch.context() as imports:
    imports.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from scripts import advisory_check as check

LOCK = b"""
[[package]]
name="exoseeker"
source={editable="."}
dependencies=[{name="pkg-a"}]
[package.dev-dependencies]
dev=[{name="private"}]
[[package]]
name="pkg-a"
version="1.2.0"
source={registry="https://pypi.org/simple"}
dependencies=[{name="pkg-b"}]
[[package]]
name="pkg-b"
version="1.2.0"
source={registry="https://pypi.org/simple"}
[[package]]
name="private"
source={editable="testing"}
"""
RESPONSE = dict(
    info=dict(name="Pkg_A", version="1.2.0"), last_serial=58, vulnerabilities=[]
)


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    lock = tmp_path / "uv.lock"
    lock.write_bytes(LOCK)
    monkeypatch.setattr(check, "LOCK", lock)
    monkeypatch.setattr(check.metadata, "version", lambda name: "1.2.0")
    monkeypatch.setattr(
        check.requests.Session,
        "request",
        lambda *a, **kw: pytest.fail("unexpected request"),
    )
    monkeypatch.setattr(check.time, "sleep", lambda delay: None)


def test_offline_default_no_project_or_dev_dependencies(capsys):
    assert check.main([]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["mode"] == "inventory only" and "complete" not in result
    assert [r["package"] for r in result["runtime"]] == ["pkg-a", "pkg-b"]


@pytest.mark.parametrize(
    "lock",
    [
        LOCK.replace(b"pypi.org", b"internal"),
        LOCK.replace(b"pkg-b", b"../private"),
        LOCK.replace(b"1.2.0", b"1.3.0"),
        LOCK.replace(b'{name="pkg-b"}', b'{name="pkg-b",marker="condition"}'),
    ],
)
def test_invalid_or_unexpected_package_never_sends(lock):
    with pytest.raises(ValueError):
        check.audit(lock, True)


def test_pypi_retractions_and_release_identity():
    withdrawn = {"id": "withdrawn", "withdrawn": "2026-01-01T00:00:00Z"}
    data = RESPONSE | dict(
        vulnerabilities=[{"id": "active", "withdrawn": None}, withdrawn]
    )
    assert check.release(data, "pkg-a", "1.2.0") == dict(
        serial=58, ids=["active"], withdrawn=1
    )
    with pytest.raises(ValueError):
        check.release(data, "pkg-b", "1.2.0")
    with pytest.raises(ValueError):
        check.release(data, "pkg-a", "1.3.0")
    with pytest.raises(ValueError):
        check.release(
            RESPONSE | dict(vulnerabilities=[{"id": "unknown", "withdrawn": False}]),
            "pkg-a",
            "1.2.0",
        )


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [{}],
        [{}, {"next_page_token": "more"}],
        [{}, {"vulns": [{}]}],
        [{}, {"error": {}}],
    ],
)
def test_incomplete_batch(rows):
    with pytest.raises(ValueError):
        check.batch(dict(results=rows), 2)


@pytest.mark.parametrize(
    ("outcome", "expected"),
    [("match", 1), ("none", 0), ("osv error", 2), ("pypi error", 2)],
)
def test_only_public_versions_disclosed(monkeypatch, capsys, outcome, expected):
    def fake(session, url, payload=None):
        assert not session.trust_env
        assert "private" not in str((url, payload)) and "exoseeker" not in str(
            (url, payload)
        )
        if url == check.OSV:
            assert payload == dict(
                queries=[
                    dict(package=dict(name=n, ecosystem="PyPI"), version="1.2.0")
                    for n in ("pkg-a", "pkg-b")
                ]
            )
            if outcome == "osv error":
                return dict(results=[]), "hash"
            return dict(
                results=[
                    {},
                    {"vulns": [{"id": "example"}]} if outcome == "match" else {},
                ]
            ), "hash"
        if outcome == "pypi error":
            raise check.requests.Timeout("sentinel")
        name = url.split("/")[4]
        assert payload is None and url == f"https://pypi.org/pypi/{name}/1.2.0/json"
        return RESPONSE | dict(info=dict(name=name, version="1.2.0")), "hash"

    monkeypatch.setattr(check, "fetch", fake)
    assert check.main(["--online"]) == expected
    raw = capsys.readouterr().out
    assert "sentinel" not in raw
    report = json.loads(raw)
    assert report["complete"] is (expected != 2)
    assert report["packages_with_matches"] == (["pkg-b"] if expected == 1 else [])


@pytest.mark.parametrize(
    "status,body", [(302, b"{}"), (200, b"!" * (check.MAX_BYTES + 1)), (200, b"[]")]
)
def test_bounded_transport(monkeypatch, status, body):
    with check.requests.Session() as session:

        def fake(method, url, **config):
            assert (
                method == "GET" and config["stream"] and not config["allow_redirects"]
            )
            r = check.requests.Response()
            r.status_code = status
            r.headers["Content-Type"] = "application/json"
            r._content = body
            r._content_consumed = True
            return r

        monkeypatch.setattr(session, "request", fake)
        with pytest.raises(ValueError):
            check.fetch(session, "https://example.invalid")
