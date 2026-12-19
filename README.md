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
.venv/bin/exoseeker dashboard
```

Open [127.0.0.1:8765](http://127.0.0.1:8765/). The worker is separate.
Use [background services](docs/services.md) for persistent validation.
Read [dependencies](docs/dependencies.md) before redistribution.

Two known planets recovered. Two catalogued eclipsing binaries excluded.
Only one of five [development injections](experiments/README.md) met the
full recovery rule in each arm. Scientific performance remains uncalibrated.
