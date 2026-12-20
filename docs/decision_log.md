# Decision log · 2026-12-19 UTC

* Restrict ingestion to five byte-pinned control products. Review indicates
  overlap with existing surveys and insufficient evidence for discovery yield.
  The [feasibility report](../research/feasibility_report.md) prioritizes
  an adjacent-sector experiment. No discovery campaign has approval.
* Use CPython 3.12, uv.lock, a single CPU worker, stdlib sqlite3 and local
  immutable files on this M2. Five runs used about 26 MiB of live storage.
  No evidence supports a GPU purchase, PostgreSQL, distributed orchestration
  or an ORM at this scale. FITS preserves raw data. Small numeric arrays fit
  NPZ without pickle. Revisit PyArrow/Parquet, Polars or Pandas for large
  table scans. Avoid Numba until profiling indicates a bottleneck.
* Use requests with explicit byte, timeout, identity and redirect checks for
  the narrow CAOM and file endpoints. Re-evaluate Astroquery and Lightkurve
  for product diversity. Use NumPy, SciPy, Astropy BLS and Matplotlib for
  reproducible low-dependency descriptions. Reserve TLS, emcee or PyMC for
  controlled comparisons and physical fits. BATMAN is used only in isolated
  injection experiments. A read-only FastAPI view and simple HTML are adequate
  to review development results. Plotly and human curation remain later work.
* A guessed Sector 1 WASP-18 product returned NoSuchKey. Verified the sector
  lists before pinning real files. The ordinary Astropy 8.0.3 HDU verifier
  returned zero on the extensions without DATASUM. Source inspection showed
  the missing data sum was treated as zero. Full-block checks passed, and a
  single-bit data corruption was detected in testing.
* The initial exploratory diagnostic used depth_half, which evaluates a
  half-period model. The installed documentation specifies depth_phased for
  half-phase eclipses. Corrected before the stored control runs and added a
  regression on an isolated box. Do not infer an EB solely from a secondary.
* An editable install disappeared from Python's path when .pth files became
  hidden. A concurrent environment sync also interrupted report generation.
  Use a non-editable wheel, rebuild explicitly and avoid sync during a run.
  BATMAN imported distutils on Python 3.12. Setuptools supplies it.
* Do not change cuts after viewing injections. Two accurate joint peaks
  failed coverage and weaker signals competed with a residual harmonic.
  Keep these failures in the record and test masking separately.

## Validation review release 0.2.0

* Keep the live BLS identity unchanged. Supplementary TLS results,
  BATMAN fits, Gaia fields, source snapshots and diagnostic jobs attach
  to known runs. This preserves the old plots and evidence hashes. A
  changed software version alone must not trigger another transit search.
* A period in TESS-EBs also matched the known WASP-18 planet control.
  Present conflicting labels and check phase overlap before any exclusion.
  Never convert pipeline agreement into a planet probability. Both BLS
  and TLS returned the same half-period binary alias.
* The paired masking result confounds coverage and recovery. A shared
  template also attenuated depth in four of five shared-sample comparisons.
  Retain the original cuts. The template is exploratory and distinct from
  the proposed physical-model trial. Limb darkening sensitivity exceeded
  the bootstrap spread in both planet fits. Report the conditioning.
* Permit one 57,038,400-byte pinned target pixel product for the closest
  Gaia neighbor case. Raw data belong in verified snapshots. Original
  hardlinks shared an inode with the mutable named cache. Separate copies,
  verify length and SHA-256 and recreate the cache independently at restore.
* A staged install reused an older schema from a cached wheel. Include
  packaged source paths in uv cache keys, force a non-editable reinstall
  and compare built assets before switching. The browser now has local
  review and pause controls. Keep it on IPv4 loopback with a separate
  validation worker. No login items installed. Port 8765 was also in use
  by a separate HTTP service. Use 8766 for this checkout.
* Earlier test snapshots logged temporary paths in live backup events.
  Preserve those historical records. Current integration tests suppress
  operational logging for scratch copies. A subsequent verified worker
  backup supersedes the temporary latest-backup time. Use independent
  storage in production.

## Independent controls and paired validation · 2026-12-19 UTC

* Keep the original four control stars distinct from the [12-host
  pilot](benchmark_pilot.md), the [TOI-270 experiment](multi.md) and
  synthetic draws. Restrict new retrieval to separately named products
  in frozen experiments. The worker's scientific target list stays
  bounded. Retire inspected hosts from independent evaluation of future
  changes. Resolve aliases and neighboring apertures before designing
  larger splits.
* Freeze the pilot sample and scoring before photometry (`0789256`).
  Exclude TIC 25155310 from the binary stratum because the PS ephemeris
  identifies WASP-126 b at the same period. Archive the exclusion and
  incomplete TOI cross-check on its replacement. Keep measurement blind
  to the remaining labels. TIC 9727392 escaped the flags despite its
  TOI false-positive label. TIC 25078924 was unresolved. Treat neither
  case as a successful binary rejection. All six planet ephemerides
  matched, with a descriptive lower 95% Wilson bound near 61%.
* Freeze the [paired grid](paired_trials.md) in `ec5b20b` after the
  five-trial exploratory comparison. Keep failures in the denominator.
  The extra 12 recoveries after phase subtraction coincide with changed
  window support and unequal control trigger counts. Preserve both the
  80-draw unconditional and the 68-draw common-window comparisons. The
  conditional experiment cannot justify deploying template subtraction.
* In response, freeze a separate [conditional calibration](calibration.md)
  in `81135cc`. Use 999 fitting and 1,000 evaluation sign draws per
  host, followed by 640 injections in total. Freeze thresholds before
  evaluation. Preserve each verified prefix under the [recovery
  contract](calibration_store.md). Checkpoint counts measure progress.
  No outcome is available yet. The 5% transformed-series budget cannot
  certify the prospective 1% per-host requirement.
* For [TOI-270](multi.md), freeze three known planets and three
  successive passes before acquisition (`a11e0d9`). Mask only the
  measured windows and checkpoint each removal against its parent.
  Recovering c, d and b on one time series supports testing this method
  further. Fix and calibrate any general stopping rule, including all
  passes in the trigger statistic, before testing on untouched systems.
* Keep the [feasibility assessment](../research/feasibility_report.md)
  provisional. The paired equivalence calculation depends strongly on
  how often arms disagree. Estimate that range and simulate the joint
  decision rule on independent host groups before proposing a population
  or compute budget. These calculations authorize no discovery run.

## Service and validation boundaries · 2026-12-19 UTC

* Use per-user launchd supervision for the current Mac. Test supervisor
  recovery on a private clone so that killing the test process cannot stop
  the installed worker. Adopt a running calibration writer only if PID,
  creation time, user, command and working directory agree. Its writer
  lock remains authoritative. Retry failed snapshots separately from the
  daily success interval. The web UI queues requests without access to a
  user-provided path.
* Include study inputs, protocols, all independent measurements and rendered
  figures in immutable manifests. A checksum failure blocks that export.
  The system studies are pinned to specific archived files, including
  timestamps. A rerun needs independent provenance. Keep synthetic
  experiments and validation signals separate.
* Preserve all original pilot scores. The [two post hoc checks](pilot_diagnostics.md)
  show why a wider box can satisfy a duration-dependent rule despite worse
  event timing. Future protocols should specify independent timing
  tolerances before inspecting outcomes. For [TOI-2180 b](single.md)
  report an event and conditional recurrence tests. Never assign a
  period from the external reference to the blind search.
* Record 48-hour windows of two-minute samples. Keep summary counts even
  after the raw sampling history expires. An empty slot is missing evidence.
  A complete set of samples cannot establish continuous availability.

## Return visits and independent controls · 2026-12-19 UTC

* Freeze exact public releases, processing configuration and limits
  before admitting validation work. Keep a larger metadata inventory
  than the scientific allowlist. Register plans paused and require an
  audited reason for lifecycle changes. Give never-served targets first
  turn by visit count and estimated transfer cost, then rotate by the
  last turn. Require an entire prior graph before adding a sector.
* Preserve the failed [secondary-warning trial](prospective.md).
  Its new warning on WASP-121 b violated a preset acceptance condition.
  Do not modify the live flag rules or reuse these targets for tuning
  and scoring. Thirty-three previously examined TICs are now reserved.
* User-requested detrending is a separate job. Keep its measurements
  out of signal grouping and preserve the original result. A comparable
  signal in shared cadences cannot independently establish a transit.
* Keep [physical fits](returns_fit.md), [TLS results](return_tls.md)
  and dated catalog assessments as supplements. The catalog request
  is shared across the current tiny cohort to avoid duplicate queries.

## Dashboard visual language · 2026-12-20 UTC

* Use the requested [HexGuard palette and type scale](https://github.com/HexGuard-Security/hexguard-brand/blob/519f366655af76e8473ccd0a21eeff2d1a680917/tokens/colors.css)
  and the [site styling](https://github.com/HexGuard-Security/hexguard/blob/6b262facbd1d35ccf113f6679ce6d9fb16211dbf/src/styles/global.css)
  as references, accessed 2026-12-20. Retain a distinct ExoSeeker orbital
  mark and illustration. The [brand license](https://github.com/HexGuard-Security/hexguard-brand/blob/519f366655af76e8473ccd0a21eeff2d1a680917/LICENSE)
  reserves the original assets. Bundle only independently sourced
  [open fonts](font_sources.md). Preserve the reader's light theme option.
* The event strip exposes the stored time and sample count for each
  sampled center. Keep calendar gaps visible and separate that selection
  from the human assessment of the signal. No new API or worker state
  is needed for browsing.

## 2026-12-20 UTC · Backup capacity

* Move verified old copies by same-volume rename into a separate history
  directory under the private backup root. Keep the five newest original
  snapshots in place, including the referenced recovery kit sources.
  Preserve the 14-copy scheduler limit. A local archive protects history
  while leaving the physical disk failure risk unresolved. No external
  physical disk appeared in the macOS inventory.

## 2026-12-20 UTC · Scientific controls and runtime isolation

* Keep the new primary-shape warning outside operational decisions.
  Its predeclared criterion required only one additional matched binary.
  Five matched binaries still escaped it. Four unmatched peaks remain
  in the denominator. Keep the earlier failed secondary warning separate.
* Check physically incompatible unit-baseline depths and nonpositive
  event medians after scoring without clipping or reclassifying the data.
  Retire both partitions before considering a new independent sample.
* Preserve the pinned scientific lock and provide [separate staging](installation.md#isolated-operations-environment)
  for the packaging fixes. The protected record of the first calibration
  binds the original lock. The two advisories concern packaging paths.
  Replacing a running installation would interrupt the stability test
  and risk the service. Do not promote the updated environment on the
  basis of compatibility tests alone.

## 2026-12-20 UTC · Scientific Submission Centre

* Limit the workflow to rehearsals against verified completed development
  controls. Independent follow-up, peer review, ExoFOP registration and
  scientific confirmation require evidence and authority outside this app.
  Keep private annotations distinct from scientific measurements and
  outside the draft. Each run has its own history across revisions.
* Recompute the evidence fingerprint on reads, writes and downloads. A
  revision number alone misses refreshed catalogs. An evidence checksum
  alone misses another reviewer's decision. Check both.
* Keep the installed worker in place during the stability observation.
  The [dashboard release](operations.md#dashboard-release-on-this-mac)
  uses immutable-by-convention versioned sources and the same locked
  dependencies. Verify old worker source hashes against a named ancestor
  in [private recovery kits](recovery.md#snapshots-from-an-earlier-worker).
  Never infer a matching revision or waive a mismatch.

## 2026-12-20 UTC · Repository presentation and handoff

* Stop the two user services with the existing CLI. Retain the installed
  login definitions and the previous checkpoints. Do not resume to produce
  screenshots. Use a checked, read-only historical snapshot with local
  browser request interception.
* Keep GitHub private. Use versioned Markdown as the documentation
  home. The Wiki Git remote remained unavailable after the update. Use the
  account's existing repository features without changing visibility,
  buying services or enabling paid scanning. Keep the documentation
  workflow manual. Dependabot fixes require human review of scientific
  lock compatibility before merge.
* Package the existing 0.2.0 software as a validation release. Exclude
  datasets, backups and case exports. A software release carries no
  authority to start a survey, submit a candidate or publish findings.

## 2026-12-20 UTC · Attribution and backlog

* The owner chose use, modification and redistribution with mandatory
  credit in each public report of a result, including work with a fork.
  The [custom license](../LICENSE.md) replaces the interim notice.
  A [citation file](../CITATION.cff) provides a suggested reference.
  Researchers retain discovery credit. Keep data and third-party notices
  separate and check [dependency terms](dependencies.md) before bundling.
* Keep the repository private and the validation tag unchanged. Use
  [priority labels](next_steps.md#github-handoff) to order work. Recording
  an issue grants no permission to restart, run new hosts or publish.
