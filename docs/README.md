# ExoSeeker documentation

ExoSeeker tests transit searches on selected observations from NASA's
Transiting Exoplanet Survey Satellite (TESS). **Validation only.** The
worker accepts pinned controls. Separate experiments test changes to the
methods. No result here establishes a new planet.

[Project overview](../README.md) · [Screenshot gallery](gallery.md) · [Methods in diagrams](visual-methods.md) · [Scientific methods](scientific_methods.md) · [Known limitations](known_issues.md) · [Roadmap](next_steps.md)

## Start with a known signal

1. **Set up a fresh checkout.** Review the [packaging advisories](advisories.md),
   then follow [installation](installation.md#fresh-checkout). The first
   validation downloads five pinned light curves for four stars, about
   10 MB in total. After verification and export, look for five control
   ZIPs under `results/validation/`. Extract each into its own folder and
   open `report.html` with `diagnostics.png` alongside it. This works
   offline without starting a service.
2. **Find WASP-18 b.** Compare Sector 2 with Sectors 2 and 3 together in
   the [measured results](implementation_status.md#measured-results--2026-12-19-utc).
   Both searches include Sector 2. Count them as two measurements of one
   host with shared observations.
3. **Try a counterexample.** For TIC 9054370, the standard search and
   [a separate comparison](tls.md#measured-results) found a period near
   1.595 days, half the catalogued orbital period of this eclipsing binary.
   Folding at that period puts alternating eclipses together. Compare odd
   and even depths, then inspect the [pixel evidence](pixels.md).
4. **Inspect the plots.** The [dashboard guide](dashboard.md) covers phase
   folding, individual events and review history. Additional sectors,
   studies and attachments in the screenshots require separate inputs.

The [installation test notes](installation.md#tests-and-startup) distinguish
offline tests from cases that require archived inputs. The deployment log
records a particular machine. Use its dates, counts and paths as historical
context when comparing with your own installation.

> [!TIP]
> A known-planet recovery can still have conflicting catalog labels.
> In the [WASP-18 example](catalogs.md), check the host identity, period
> ratios, epoch and overlapping events before resolving an association.
> Missing catalog matches leave novelty unknown.

## Follow the evidence

| Question | Where to look |
| --- | --- |
| Which observations were eligible? | [Archive inventory](inventory.md) · [Pinned inputs](../src/exoseeker/controls.json) · [Return visits](return_visit.md) |
| How did the search measure the dip? | [Photometry and Box Least Squares](scientific_methods.md#measurement) · [Coverage and centroids](scientific_methods.md#development-diagnostics) |
| Does the result change with the method? | [Detrending experiments](detrending.md) · [Requested sensitivity check](sensitivity.md) · [Transit Least Squares](tls.md) · [Physical fits](fits.md) |
| Does it persist in later observations? | [Return-visit search](return_visit.md) · [Transit Least Squares comparison](return_tls.md) · [New fits](returns_fit.md) |
| Could a nearby source explain the signal? | [Catalog cross-checks](catalogs.md) · [Gaia neighbours](gaia.md) · [Difference images](pixels.md) |
| Which detections belong together? | [Association rules](associations.md) · [Signal review and corrections](signal_review.md) |
| What stays private in a draft? | [Submission Centre](dashboard.md#scientific-submission-centre) · [Evidence checks](submission_checks.md) · [Case history](casebook.md) · [ZIP contents](dossier.md) |

## Evaluate the methods

A recovery matches a reference under a study's rules. A flag identifies
something to inspect. Keep unresolved results in the denominator and
check the [outcome definitions](scientific_methods.md#interpreting-an-outcome)
before comparing studies.

| Investigation | Protocol and findings |
| --- | --- |
| Removing a known signal | [Initial injections](../experiments/README.md) → [Masking versus subtraction](mask_comparison.md) → [Paired trials](paired_trials.md) → [Completed calibration](calibration.md). The two development stars cannot establish a survey false-positive rate. |
| Detecting eclipsing binaries | [Twelve-host pilot](benchmark_pilot.md) → [Two missed cases](pilot_diagnostics.md) → [Prospective warning test](prospective.md). The proposed warning failed its preset rule. |
| Checking transit shape | [Independent shape test](blind_vetting.md) · [Input quality audit](blind_cohort.md). Five matched binaries escaped the warning. |
| Looking beyond the strongest periodic signal | [Three planets in TOI-270](multi.md) · [Single event in TOI-2180 b](single.md). Each study used one selected system. |
| Investigating other explanations | [Stellar variability](variable.md) · [Instrumental false alarm](instrumental.md). The unmatched peaks remain unresolved. |

### Plan an independent study

Read the [feasibility assessment](../research/feasibility_report.md) and
[research questions](../research/research_gaps.md). Check the
[literature review](../research/literature_review.md),
[pipeline comparison](../research/pipeline_comparison.md),
[catalog coverage](../research/catalog_coverage.md) and
[bibliography](../research/references.bib) for prior work. Use the
[target selection strategy](../research/target_selection_strategy.md)
and [host partition rules](partitions.md#future-studies) before choosing
a new evaluation set. Broad searches require separate scientific review,
operational checks and explicit owner approval.

## Operate and maintain a local installation

| Task | Guides |
| --- | --- |
| Understand job reuse and restart | [Architecture](architecture.md) · [Database schema](database_schema.md) · [Calibration checkpoints](calibration_store.md) |
| Manage an existing installation | [Operations](operations.md) · [Service managers](services.md) · [Resource limits](budgets.md) |
| Protect private records | [Backup and recovery](recovery.md) · [Independent storage](budgets.md#copy-a-verified-snapshot-to-a-different-disk) |
| Audit a deployment | [Readiness checks](readiness.md) · [Stability record](stability.md) · [Implementation and test history](implementation_status.md) |
| Review a change | [Decision log](decision_log.md) · [Dependencies](dependencies.md) · [Font licences](font_sources.md) · [Upgrade procedure](installation.md#upgrade-an-existing-deployment) |

Treat snapshots as private. They contain local reviews and research notes.
Back up any unattached experiment files separately.
See [Contributing](../CONTRIBUTING.md) for reproducible reports and
the [security policy](../SECURITY.md) for sensitive issues.
