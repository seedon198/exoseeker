# Contributing to ExoSeeker

ExoSeeker tests transit searches against selected TESS observations. A
reproducible missed signal, a documented alias or a clearer explanation of
a limitation can be as useful as a successful recovery.

Read the [code of conduct](CODE_OF_CONDUCT.md) before participating.

## Choose a starting point

| Goal | Where to go |
| --- | --- |
| Ask a question or explore a method | [Discussions](https://github.com/seedon198/exoseeker/discussions) |
| Report a bug, a control discrepancy or a concrete improvement | [Issue forms](https://github.com/seedon198/exoseeker/issues/new/choose) |
| Report a possible security or privacy flaw | [Security policy](SECURITY.md) |
| Understand the current evidence | [Methods](docs/scientific_methods.md) · [Known limitations](docs/known_issues.md) · [Validation record](docs/implementation_status.md) |

Search existing issues first. Keep unpublished signals, private reviews and
operational files out of all repository conversations and attachments.

## Work in a fresh checkout

Read the [working agreement](AGENTS.md). Review [installation](docs/installation.md)
and [packaging advisories](docs/advisories.md) before using the historical
research lock. Use Python 3.12 and uv in a checkout separate from any
running services. The following commands use a POSIX shell.

```sh
uv sync --locked --no-editable --reinstall-package exoseeker
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/python -m pytest -q -rs
```

Pytest includes the working source tree. Use `PYTHONPATH=src` before a CLI
command to try uninstalled edits. The non-editable package otherwise reflects
the last install. For a quick check of the transit search on synthetic inputs,
run `.venv/bin/python -m pytest -q tests/test_science.py`.

The default suite skips tests that require local observations or saved
studies. Run relevant [real-data checks](docs/installation.md#tests-and-startup)
on a disposable restore. Use the [browser check](docs/dashboard.md#optional-browser-smoke-test)
for dashboard changes. Record commands, inputs, failures and skipped tests.

## Check a documentation change

Stage new pages and illustrations so Git can find them. Run
`python3 scripts/check_docs.py` from the checkout with Python 3.12.
This checks local inline links, heading anchors, PNG signatures and SVG
parsing. It does not contact archives or verify remote links. Inspect
the [gallery](docs/gallery.md) visually and keep private information
out of screenshots. The [documentation workflow](.github/workflows/documentation.yml)
runs the same check on manual request. It has read-only repository access.

## Make the evidence reviewable

- **Methods** — State a falsifiable hypothesis, comparison method and
  recovery rule. Freeze host splits before tuning. Record the target,
  sector, product version, checksum, seed, units and time standard where
  relevant. Keep negative outcomes and [reserved hosts](docs/partitions.md)
  visible. Separate injections from observational results.
- **Persistence** — Explain how the change affects prior checkpoints,
  evidence and human decisions. Test interrupted writes, retries and
  restores on disposable data when changing storage.
- **Documentation** — Link claims to primary sources or reproducible tests.
  Check local links and redact personal information in screenshots.

Keep each pull request focused. Include the reason, observed result and
remaining uncertainty. Exclude downloaded data, generated reports,
credentials, logs and backups from commits. Changes that would expand
the target population or publish findings require separate owner approval.
