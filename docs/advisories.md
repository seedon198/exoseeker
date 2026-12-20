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

## Isolated compatibility check · 2026-12-20 UTC

Tested the [setuptools 84.1.0 wheel](https://pypi.org/project/setuptools/84.1.0/#files)
in a disposable directory on this Mac. The [release API](https://pypi.org/pypi/setuptools/84.1.0/json)
and OSV batch query for that exact version both returned no matches on
2026-12-20 UTC. The wheel was 819,380 bytes. SHA-256
`5231689c6ac8156cd155cfb98c3fd6fb252c3e7e9bd3d78b64d3c55f132624c9`
matched both published PyPI listings. Verified the wheel archive and
package identity before installation. The PyPI file listing indicated
no provenance attestation.

The rehearsal used a Git archive of `2938922`, a copy of a quiescent
control snapshot and three earlier visit-fit JSON files. An isolated
`uv sync --offline --frozen --no-editable` used copy mode and a private
environment. Ran the tests below with CPython 3.12.13, BATMAN 2.5.3,
one numerical thread and the existing `uv.lock`. Repeated with a local
hash-pinned wheel using uv offline with no index and no dependency
resolution. The two environment listings differed only in setuptools.
Both runs used a temporary source checkout as the working directory.
Here `python` denotes the disposable environment's interpreter.

```sh
EXOSEEKER_TEST_DATA="$scratch/observations" \
EXOSEEKER_RETURN_FIT_STORE="$scratch/observations" \
PYTHONPATH="$PWD/src" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
VECLIB_MAXIMUM_THREADS=1 python -m pytest -q -rs \
  tests/test_fit.py tests/test_masks.py tests/test_paired.py \
  tests/test_returns_fit.py tests/test_calibration_run.py
```

| Version | Focused tests | Wall time | Environment consistency |
| --- | --- | --- | --- |
| 80.10.2 | 32 passed, 0 skipped | 53.09 s | Frozen installation, two BATMAN test-file syntax warnings |
| 84.1.0 | 32 passed, 0 skipped | 12.92 s | One conflict in uv pip check with the project's setuptools constraint |

The second run reused caches. The times cannot establish a performance
advantage. The [return-fit test](../tests/test_returns_fit.py) replayed
the Sector 28 WASP-4 b fit, plot values and 256 bootstrap draws against
the previous record. The [paired test](../tests/test_paired.py)
used WASP-18 Sectors 2 and 3 and WASP-4 Sector 2. In an additional
comparison of the first injection for each host, seeds were
`[2026121931, TIC, 1, 0, 0, 0]`. Full factors had 31,154 and 18,299
points respectively. SHA-256 values of all 14 little-endian float64
arrays matched across environments, covering injected factors and time,
flux and error for both processing methods on both stars.

This is focused numerical compatibility evidence. The new version still
violates the declared environment and the advisory finding on the live
pin remains open. Neither the operational installation nor the repository
lock changed. The [return fitter](../experiments/returns_fit.py) and
[prospective configuration](../config/prospective.json) bind the earlier
lock digest. Preserve that environment for historical replay. Create a
separately versioned environment, run the full regression and rehearse
restore with updated provenance before considering deployment.

## Isolated install with corrected package metadata · 2026-12-20 UTC

After the initial override rehearsal, uv resolved a clean candidate
with a direct requirement of `setuptools==84.1.0`. The resulting lock
SHA-256 is `ef3933581c6dc7b5f197aa3662fa4390dd6ba06ec8075dc41ce42876739e0448`.
Only setuptools changed version. See the [new command](installation.md#isolated-operations-environment)
for isolated staging from a committed revision. Tests compare the
package entries and reject changes to the original or projected lock.

The candidate with test dependencies passed `uv pip check`. Running its
interpreter on the committed source and the historical experiment inputs
passed 393 tests in 205.87 s. A further group of 43 passed after adding
the staging and readiness checks. The source checkout still holds the
original lock needed to authenticate historical protocols. These tests
exercise a changed interpreter environment against that frozen record.
They do not authorize recording historical work as newly generated
with the old lock or resuming an interrupted study in a changed environment.

A separate `--no-dev` runtime installation from `e6c8650` passed
`uv pip check` and the offline 37-package version inventory. The worker
restored a trusted snapshot with 82 completed jobs and 83 total attempts.
A drain left the attempt count unchanged, and verification passed before
and after. Reports, groups and studies agreed. CPU pressure changed the
reported resource limit status during the rehearsal. The installed login
services remained untouched. Review these changes before a planned cutover.
