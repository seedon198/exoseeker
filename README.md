# ExoSeeker Observatory

A local research pipeline for testing transit searches on public TESS light
curves. **Validation only.** A known-signal recovery is a development control.
No discovery campaign is authorized. No model service, API keys or paid
infrastructure are needed for the control run.

![ExoSeeker showing the phase-folded transit of WASP-18 b in TESS sectors 29 and 30](docs/screenshots/overview.png)

The [signal explorer](docs/dashboard.md) folds observations from two TESS
sectors around the predicted transit of WASP-18 b. Each tick below the
plot opens one sampled event.

<details>
<summary>See an individual event and the mobile dashboard</summary>

**WASP-4 b · TESS sector 28**

The highlighted tick selects event 14 of 15. The white line shows the fitted box.

![WASP-4 b flux around the predicted center of event 14](docs/screenshots/event.png)

**Mobile overview**

<img src="docs/screenshots/mobile.png" width="390" alt="Narrow-screen dashboard with the WASP-18 b transit plot and event selector">

</details>

<details>
<summary>See the Scientific Submission Centre</summary>

![Local evidence checklist, conflicting catalog labels and the empty private journal for the WASP-18 b control](docs/screenshots/submissions.png)

The [submission centre](docs/dashboard.md#scientific-submission-centre)
supports private review and printable drafts. The conflicting catalog
labels remain visible alongside the known-signal recovery. All current
cases are development controls. External submission is disabled.

</details>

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

## Current local deployment

On this Mac the worker and [dashboard](http://127.0.0.1:8766/) run as
separate [login services](docs/services.md). Open [Studies](http://127.0.0.1:8766/#studies)
for completed controls and the 4,638-pair two-host calibration.
[Campaigns](http://127.0.0.1:8766/#campaigns) shows the four pinned
[return visits](docs/return_visit.md), the published archive inventory,
stage progress and versioned controls. [Review](http://127.0.0.1:8766/#review)
can queue an alternate detrending check and a catalog refresh.
[Submissions](http://127.0.0.1:8766/#submissions) opens the evidence checklist,
case journal and [draft ZIP](docs/dossier.md) for a completed control.
[System](http://127.0.0.1:8766/#system) shows sampling gaps, audits,
synchronization and backup status. A closed browser is fine. Logged-out,
sleeping and powered-off machines do no scheduled work.

Check a running installation from this directory without modifying its
environment. Use a matching release for the database schema.

```sh
.venv/bin/exoseeker status
.venv/bin/exoseeker soak
PYTHONPATH=src .venv/bin/exoseeker verify
PYTHONPATH=src .venv/bin/python -m scripts.readiness --root data
```

## Run the controls in a fresh checkout

Review [the packaging advisories](docs/advisories.md) and the
[separate runtime](docs/installation.md#isolated-operations-environment).
The following commands use the historical research lock.

From this checkout with uv installed, use

```sh
uv sync --locked --no-editable --reinstall-package exoseeker
.venv/bin/exoseeker validate
.venv/bin/exoseeker export results/validation
.venv/bin/exoseeker start --port 8766 --backup-dir "$PWD/backups"
```

Open [ExoSeeker Observatory](http://127.0.0.1:8766/). The [dashboard](docs/dashboard.md)
and validation worker run as separate local processes on POSIX hosts.
Press **⌘K** or **Ctrl+K** to find a target, sector or workspace.
Select a tick beneath the chart to inspect an individual sampled event.
Use `.venv/bin/exoseeker status` to inspect them and `.venv/bin/exoseeker stop`
to stop the pair. Stop before upgrading or running another worker. For login
startup see [services](docs/services.md). Make an independent backup on
another disk. Read [dependencies](docs/dependencies.md) before redistribution.

## What the controls show

The original four-host queue recovered two known planets. Both catalogued eclipsing binaries also had
strong signals. [BLS and TLS](docs/tls.md) agreed even on a half-period
alias. [Five catalog checks](docs/catalogs.md) found conflicting labels for
WASP-18. No control is an unreported candidate. No survey rate is calibrated.

* Inspect [physical fits](docs/fits.md), [alternative detrending](docs/detrending.md),
  [Gaia fields](docs/gaia.md) and the [pixel follow-up](docs/pixels.md).
  The guides explain how to generate and attach optional evidence. The worker
  checks catalog snapshots separately from the BLS search.
* Compare the [original injections](experiments/README.md) and [paired masking
  experiment](docs/mask_comparison.md). Five injections into one host are
  development data. See the larger [paired trial](docs/paired_trials.md)
  and [conditional calibration](docs/calibration.md) for follow-up.
* Read the [12-host pilot](docs/benchmark_pilot.md) and its [two binary
  exceptions](docs/pilot_diagnostics.md). All six planet ephemerides matched.
  Four of six binaries matched and were flagged. Keep the two other outcomes
  in the denominator. These targets have now been inspected.
* Inspect the [three-pass TOI-270](docs/multi.md) and [single-event TOI-2180 b](docs/single.md)
  recoveries. These selected systems test their algorithms on specific
  inputs. No survey performance, candidate status or novelty follows.

* [Stellar variability](docs/variable.md) and an [instrumental false alarm](docs/instrumental.md)
  provide additional stress tests. Their unmatched peaks remain unresolved.
  The [host partition checker](docs/partitions.md) excludes inspected targets
  from new evaluation proposals. The [prospective test](docs/prospective.md)
  on 12 additional hosts rejected the proposed warning. A separate
  [primary-shape test](docs/blind_vetting.md) on 24 new controls added
  one matched binary warning and no matched planet warnings. Five
  matched binaries still lacked warnings.
  The next-cohort checker excludes all 57 reserved TICs.
* The [readiness audit](docs/readiness.md) shows missing samples,
  catalog conflicts and unmet criteria. Use [the recovery guide](docs/recovery.md)
  and [independent storage checks](docs/budgets.md) before relying on this host.
