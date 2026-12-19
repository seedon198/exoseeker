# ExoSeeker Observatory

A local research pipeline for testing transit searches on public TESS light
curves. **Validation only.** A known-signal recovery is a development control.
No discovery campaign is authorized. No model service, API keys or paid
infrastructure are needed for the control run.

Start with [installation](docs/installation.md), [operations](docs/operations.md)
and the [measured results and acceptance record](docs/implementation_status.md).
Review the [feasibility assessment](research/feasibility_report.md) and
[limitations](docs/known_issues.md) before interpreting outputs.

* [Roadmap](docs/next_steps.md) · [architecture](docs/architecture.md) ·
  [database](docs/database_schema.md) · [recovery](docs/recovery.md)
* [Methods](docs/scientific_methods.md) · [decisions](docs/decision_log.md) ·
  [literature](research/literature_review.md) · [pipeline comparison](research/pipeline_comparison.md)
* [Catalog coverage](research/catalog_coverage.md) · [opportunities](research/research_gaps.md)
  · [selection protocol](research/target_selection_strategy.md)

## Run the controls

From this checkout with uv installed, use

```sh
uv sync --locked --no-editable --reinstall-package exoseeker
.venv/bin/exoseeker validate
.venv/bin/exoseeker export results/validation
.venv/bin/exoseeker start --port 8766 --backup-dir "$PWD/backups"
```

Open [ExoSeeker Observatory](http://127.0.0.1:8766/). The [dashboard](docs/dashboard.md)
and validation worker run as separate local processes on POSIX hosts.
Use `.venv/bin/exoseeker status` to inspect them and `.venv/bin/exoseeker stop`
to stop the pair. Stop before upgrading or running another worker. For login
startup see [services](docs/services.md). Make an independent backup on
another disk. Read [dependencies](docs/dependencies.md) before redistribution.

## What the controls show

Two known planets recovered. Both catalogued eclipsing binaries also had
strong signals. [BLS and TLS](docs/tls.md) agreed even on a half-period
alias. [Five catalog checks](docs/catalogs.md) found conflicting labels for
WASP-18. No control is an unreported candidate. No survey rate is calibrated.

* Inspect [physical fits](docs/fits.md), [alternative detrending](docs/detrending.md),
  [Gaia fields](docs/gaia.md) and the [pixel follow-up](docs/pixels.md).
  The guides explain how to generate and attach optional evidence. The worker
  checks catalog snapshots separately from the BLS search.
* Compare the [original injections](experiments/README.md) and [paired masking
  experiment](docs/mask_comparison.md). Five injections into one host are
  development data. Keep the held-out population separate.
