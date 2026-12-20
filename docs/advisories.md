# Public dependency advisory check

The [audit script](../scripts/advisory_check.py) inventories the runtime
closure of [uv.lock](../uv.lock) and requires exact installed version
matches. Run from the locked environment. The first command is offline.
The second discloses the names and versions of those public PyPI
distributions to PyPI and OSV over HTTPS.

```sh
.venv/bin/python scripts/advisory_check.py
.venv/bin/python scripts/advisory_check.py --online
```

The query excludes the local application, dev dependencies, file paths,
source, credentials and scientific data. A conditional runtime edge,
multiple pins for a package, unexpected source or mismatched installation
requires review before querying. The script does not install anything.
It uses one batch [OSV metadata query](https://google.github.io/osv.dev/post-v1-querybatch/)
and paced [PyPI release JSON](https://docs.pypi.org/api/json/#get-a-release)
requests with a one MiB limit each, no redirects or automatic retries.
The [PyPI API policy](https://docs.pypi.org/api/) describes CDN caching.
Both sources can incorporate the same upstream reports. Pagination,
inconsistent releases, missing responses and transport failures leave
coverage incomplete. PyPI records with valid withdrawal dates are counted
separately.

Read the JSON mode first. Exit 0 for the offline inventory only checks
versions. An online run exits 0 on complete replies with no matches,
1 on complete replies with at least one match, and 2 on errors or
incomplete coverage. Preserve dated JSON outside Git for later comparison.
Advisories may change. A clean query cannot establish absence of defects
or verify installed wheel contents. The check excludes Python itself,
native system libraries, vendored components, build isolation, optional
tooling and other lockfiles.

## Recorded findings · 2026-12-20 UTC

The 00:55:47 UTC online check returned exit 1. All 37 public runtime
distributions matched the installation, and both sources answered for all
37. Both listed the following three identifiers on setuptools 80.10.2.
These map to two advisories. The other 36 packages returned no matches.
Sources below and the API references above were accessed 2026-12-20 UTC.

| Upstream record | Scope and remediation |
| --- | --- |
| [GHSA-h35f-9h28-mq5c](https://github.com/pypa/setuptools/security/advisories/GHSA-h35f-9h28-mq5c) and [PYSEC-2026-3447](https://osv.dev/vulnerability/PYSEC-2026-3447) share CVE-2026-59890 | macOS source-distribution file exclusions. The original advisory lacks a patched version field value. The [setuptools 83.0.0 release notes](https://setuptools.pypa.io/en/latest/history.html#v83-0-0) and [OSV record](https://api.osv.dev/v1/vulns/GHSA-h35f-9h28-mq5c) identify the correction. |
| [GHSA-xmj3-9gf7-h52w](https://github.com/pypa/setuptools/security/advisories/GHSA-xmj3-9gf7-h52w) | Legacy Windows wheel installation. The maintainer identifies 84.1.0 as patched. |

This version match does not demonstrate exposure through the observatory.
The project uses Hatchling for builds. BATMAN experiments import setuptools
for distutils on Python 3.12. The [project constraint](../pyproject.toml)
requires setuptools below 81. Preserve earlier science environments for
reproduction and validate any dependency migration separately.

* Lock SHA-256 was `3e6ad3dce1d99d1727845cebe85582a4a9af04c68850869868f770b05ca1d81c`.
* OSV batch reply SHA-256 was `d2bec05fff0d08573570cef6a036a9b6b580709f28ef4474c37209c10166e090`.
* [PyPI setuptools 80.10.2](https://pypi.org/pypi/setuptools/80.10.2/json)
  returned serial 42507617 and SHA-256
  `9a92e88b5a4493c35c35caa9728b44b2fc82fe2f34798f53841fae00fb75fe0d`.
* All 18 [offline tests](../tests/test_advisory_check.py) passed in 0.07 s.
