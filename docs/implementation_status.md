# Implementation status

2026-12-19 UTC. Empty directory initialized as a Git repository. macOS 26.7.2
arm64, M2 (8 CPU and 8 integrated GPU cores), 8 GiB RAM, approximately 81 GiB
free initially. uv installed CPython 3.12 dependencies. MAST, STScI TESS, NASA
Exoplanet Archive, ExoFOP, ESA Gaia and ADS landing requests followed redirects
to HTTP 200. Landing pages alone do not verify API access. Phase 0 review and
bounded validation in progress. No discovery enabled.

## First real recovery

Five pinned SPOC files downloaded from MAST. SQLite recorded 32 completed
sector-2 stages, then eight additional stages for the two-sector WASP-18 run.
All 40 artifacts verified. The first joint report attempt failed when an
editable environment rebuild removed the installed module. After restoring
a non-editable install the retry completed only the report. A SQLite online
backup with the 40 artifacts passed internal integrity checks. The development
worker stopped after the bounded run. No unattended service enabled.

## Research and validation milestone

The targeted Phase 0 review and archive probes are recorded under research/.
The preliminary decision is validation only. Five synthetic injections into
two real sectors were replayed with identical trial hashes. One of five
met the full recovery rule in both search arms. [Full trial record](../experiments/README.md).

## Persistence and reconciliation milestone

Schema 2 adds per-control CAOM inventory and refresh state. Four live CAOM
requests returned 5, 8, 22 and 17 records for TIC 8989778, 9054370, 100100827
and 402026209. Only five files matched the pinned public products. No broader
target acquisition enabled. Initial suite with local real observations passed
13 tests, including subprocess interruption and recovery. Service definitions
are opt-in. No login services installed.

## Measured results · 2026-12-19 UTC

**Development only.** The [fixed references and checks](scientific_methods.md)
are external inputs. Nothing here is a newly discovered planet. Each row is
one search, with four distinct stars, five FITS products and 40 completed
jobs. The two WASP-18 rows share Sector 2. These are dependent observations.

| Control and sectors | Reference P (d) | Measured P (d) | Epoch BJD TDB | Box width (h) | Depth (%) | Windows | Search wall time (s) | Outcome |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| WASP-18 b, 2 | 0.94145223 | 0.94143509 | 2458354.458035 | 1.90 | 1.0074 | 28 | 1.73 | Recovered |
| WASP-18 b, 2 + 3 | 0.94145223 | 0.94144949 | 2458354.458035 | 1.90 | 1.0059 | 48 | 10.09 | Recovered |
| WASP-4 b, 2 | 1.33823187 | 1.33817988 | 2458355.185168 | 1.80 | 2.4209 | 18 | 2.64 | Recovered |
| TIC 9054370, 2 | 3.18995946 | 1.59494315 | 2458355.535777 | 1.80 | 2.9441 | 16 | 2.18 | Half-period alias, odd/even mismatch, excluded as EB control |
| TIC 8989778, 2 | 0.61279793 | 0.61324003 | 2458354.719858 | 2.30 | 14.5654 | 43 | 1.93 | Deep and secondary eclipse, excluded as EB control |

The WASP-18 joint fit used 31,154 quality-selected points over 52.106 days.
Its period differs by −0.24 seconds and its epoch by +4.77 minutes from
the linear reference. The WASP-4 differences are −4.49 seconds and −1.09
minutes. Box widths are about 14% and 17% shorter than reference durations
2.21 h and 2.1576 h respectively. Two targeted positives and two catalog
exclusions do not measure a survey false-positive rate. Inspect the reports
under results/validation or regenerate them with the export command.

## Acceptance ledger

The initial acceptance run of
`EXOSEEKER_TEST_DATA=data .venv/bin/python -m pytest -q` passed **14 tests**
in 21.03 s, with one Starlette warning about the test client's HTTPX adapter.
Tests combine assertions across requirements. They do not establish 36 passes.
Ruff lint and format checks passed. Real control validation was run directly,
then repeated with no additional stage attempts. Two ZIP export passes reused
the same files. Inspected the joint WASP-18 diagnostic plot.

| Requested IDs | Evidence and boundary |
| --- | --- |
| 1–2 | Real recoveries and two catalogued EB controls above. Wider planet and impostor populations untested. |
| 3–4 | Five injections on one host, two identical replays. One recovery per arm. No calibrated completeness, precision or false-alarm measurement. |
| 5–6, 15–18 | Duplicate submission, store reopen, graph reuse, real Sector 3 addition and exact equality of reconstructed WASP-18 signal dictionaries passed. |
| 7–14 | SIGKILL subprocess tests during local partial copy, after median calculation and during BLS. Simulated expiry by setting lease deadline to zero in test stores. Three abandoned attempts recovered, 16 successful stages for two runs. Stream exception simulated separately. Live MAST range 0–31 followed by 32–2004479 returned 206, assembled bytes matched the full SHA-256. No physical power cut tested. |
| 19–22 | Revision and grid changes tested at graph level. Changed test reference snapshot reran comparison and report with no new search. The second build adds a TLS comparison and scheduled remote catalog refresh. The schedule has not run for a full week. |
| 23–24 | BLS and TLS evidence aggregated on five matched validation runs. Unique candidate IDs and split/merge operations remain open. |
| 25–26 | In an isolated restore, worker and UI started separately. Loopback status showed 40 completed jobs and five reports. Stopped UI, heartbeat advanced and CLI pause/resume changed worker state. Worker shut down gracefully. No actual login/reboot test. |
| 27–30 | Injected inventory outage, interrupted stream, retries, excess disk reserve and pause tested. No physical network disconnection or actual disk exhaustion. |
| 31–32 | Online backup, restore to new root, comparison equality, all report ZIPs and hashes verified. Damaged database copy rejected. Corrupt search artifact rebuilt alone on a temporary restore. The second build separately tested restored review history. No real candidates exist. |
| 33–35 | No AI clients or credentials required. Bit-identical trial JSON and equal recovered WASP-18 signals on local replay. Test inputs isolated, real downloads allowlisted by hash, injection files explicitly labeled. Other platforms and full cross-version reproduction remain untested. |
| 36 | **Open.** Short process lifecycle checks only. No extended unattended soak. |

The system is not cleared for production. No large search, submissions,
external correspondence or public releases. Status and files live under
the ignored data directory. [Next work](next_steps.md) and
[open issues](known_issues.md) describe the release gates.

## Residual diagnosis

[Post hoc window check](../experiments/README.md#post-hoc-residual-check--2026-12-19)
on the uninjected control found only 30 of 1,197 retained in-box samples
in the central halves of the winning boxes. Removing two orbital-frequency
terms changed the highest peak. This is evidence of sensitivity to masking
and model choice. The original trial outcomes stand.

## Second build · 2026-12-19 UTC

A pre-migration online snapshot was taken. Schemas 3 and 4 add append-only
review events, catalog snapshots, cross-checks, evidence links and independent
diagnostic jobs. All 40 prior jobs and five original report identities were
retained. Only five new centroid and coverage checks ran. See [catalog
protocol](catalogs.md), [Gaia fields](gaia.md), [TLS comparison](tls.md) and
[alternative filtering](detrending.md). No wider campaign was enabled.

Five catalog sources returned data. Both WASP-18 runs have conflicting PS/TOI
and TESS-EBs labels. Both planet controls and both eclipsing binaries also
passed the BLS/TLS timing consistency diagnostic. A shared period does not
distinguish these classes. All four Gaia DR3 neighborhoods are attached
using their exact Sector 2 product pins. The live store has no test reviews.

## Interactive review milestone

The new overview, run review and system views were exercised with a local
Chromium-family browser against a restored store, including responsive
layouts, five signal views, PNG download, zoom, light/dark themes, review
actions, validation and history. Review records are separate from scientific
reports and excluded from downloaded ZIPs. The first integrated run passed
29 tests in 37.66 seconds. More checks are tracked below.

## Validation release 0.2.0 · 2026-12-19 UTC

The store contains 45 completed stage jobs on four stars and five TESS
light curves. Thirteen linked JSON payloads provide 14 associations across
five runs. These comprise five TLS results, four Gaia fields, two physical
fits and two stages of the TIC 9054370 aperture investigation. Schema 5
also keeps the original target pixel file in the immutable object set.
No detections were promoted to a candidate population.

| Measurement | Development result | Scope |
| --- | --- | --- |
| [Coverage](scientific_methods.md) | WASP-18 sector 2 had 27/28 supported windows, sectors 2+3 had 46/48. WASP-4 had 18/18. TIC 8989778 and TIC 9054370 had 42/43 and 16/16. | Three or more samples each in center and both shoulders. |
| [Physical fits](fits.md) | WASP-18 b period 0.94145243 d, duration 2.1914 h. WASP-4 b period 1.33823307 d, duration 2.1690 h. | Two selected systems. 256 resamples each. Conditional errors omit important model uncertainty. |
| [Alternative filters](detrending.md) | Ten BLS searches. Quadratic detrending decreased the two planet controls' fitted box depths by about 7–8%. | Shared observations. No reliable absolute attenuation estimate. |
| [Paired injections](mask_comparison.md) | Joint search recovered 4/5 after phase template subtraction and 1/5 after masking. Two changes were due to coverage. Three paired reports reproduced the same outcomes. | Post hoc, one host. Neither completeness nor an improved false-positive rate has been demonstrated. |
| [Pixel analysis](pixels.md) | 16 actual difference images. Both phase stacks peak at (6, 6). One neighbor projects into (6, 7). | Unresolved blends remain possible. This is an EB development control. |

The full local command `EXOSEEKER_TEST_DATA=data .venv/bin/python -m pytest -q -rs`
passed **58 tests in 17.02 s** with one Starlette HTTPX deprecation warning.
Ruff lint and format, both uv lock checks, JavaScript syntax and diff checks
passed. Installed package contents matched 26 staged source and asset files.
The [browser check](dashboard.md) passed on a restored private snapshot,
including all seven plot modes on the joint control, pixel canvases, note
persistence, ZIP privacy, settings and responsive views. Test writes used
temporary stores. A corrupted catalog summary on a copy correctly blocked
export. Earlier scratch backups had updated the operational backup time.
A regression test now checks that scratch snapshots leave that record alone.

Starting twice used the same two processes. A temporary pair passed
start/stop, failed-start rollback and unrelated-PID protection. The older
foreground dashboard was replaced with a detached loopback dashboard
on 8766 and one detached validation worker. The prior port was occupied
by a separate server. The worker made a verified snapshot at 17:50:42 UTC.
Both services persisted past the launching shell. No login item or boot
service was enabled. The backup directory is on this Mac. No evidence of
survival of hardware loss or multi-day uptime. Acceptance 36 remains open.
See [operations](operations.md) and [remaining gates](next_steps.md).

## Overnight validation work · 2026-12-19 UTC

A restored 17:50:42 snapshot isolated schema and API tests from the running
worker. Two temporary user launchd probes successfully ran the existing
verify command on scratch stores including one in Documents. The first
probe harness exited too early on the string "never exited". The corrected
harness waited for the actual exit code and captured an empty invalid list.
Sixteen tests of the store, monitor, local sessions and agent recognition
passed. The initial monitoring fixture incorrectly expected two readings
from three distinct slots. Added a same-slot duplicate, corrected that
expectation and excluded the unfinished current interval from missing
counts. Monitoring records do not themselves constitute a soak pass.

Schema 6 now indexes control signals through [audited associations](associations.md).
Schema 7 adds monitoring and a distinct archive of completed validation
studies. The [paired experiment](paired_trials.md) completed 100 checks
and the [blinded pilot](benchmark_pilot.md) measured 12 separate targets.
On a scratch copy, the pilot archive retained 33 verified files, the
paired archive 106. Repeat import added zero jobs or signal origins. Full
restore, ZIP export, detection grouping and corruption rejection passed
in a 28-test focused run. A first migration check exposed a misplaced
schema guard in store verification. Corrected the guard and re-ran both
attachment verifications and a full backup. The live service was untouched.

## Local overnight deployment · 2026-12-19 UTC

Under the same locked dependency versions and package label 0.2.0, schemas
6–8 add [grouping](associations.md), [monitored studies](operations.md)
and [calibration recovery](calibration_store.md). The schema and source
hashes distinguish this build. Main science.py and the five control
identities are unchanged. Migration took an online snapshot first at
18:17:18 UTC. Reinstalled only ExoSeeker and compared installed Python,
SQL, JSON, CSS, JS, SVG and HTML bytes with the checkout. The original
45 completed jobs stayed complete. No new science attempts in that queue.

* The release suite passed **120 tests in 24.85 s** with one Starlette
  HTTPX deprecation warning. Real-data opt-ins used an isolated restore
  plus `EXOSEEKER_PILOT=results/pilot` and `EXOSEEKER_PAIRED=results/paired`.
  The first combined run exposed a fabricated fixture with missing scientific
  links after the evidence guard was strengthened. Incomplete groups now have
  explicit refusal checks. API edit testing uses a verified scratch copy.
  The browser harness initially read the old tab before navigation finished.
  Waiting for the target panel fixed the race. Re-ran the restored-store
  browser test including Studies, Signals and mobile widths. The live
  dashboard had no page errors or width overflow at 320–1366 px in Chrome.
  No production review or association edits were submitted.
* A restored run yielded ten detections across four stable development
  groups. The [held-out pilot](benchmark_pilot.md) is separate. Twelve
  additional hosts supplied one 120 s SPOC product each (24,117,120 bytes
  in total). All six known planet ephemerides matched. Four of six binary
  controls matched and triggered diagnostics. TIC 9727392 matched without
  a flag and TIC 25078924 was unresolved. These failures stay in the
  denominator. They rule out relying on diagnostic flags alone.
* The [paired experiment](paired_trials.md) measured masking 22/80 and
  subtraction 34/80, with threshold crossings on 6/20 and 10/20 respective
  controls. On common observable cases the counts were 22/68 and 29/68.
  The follow-up [development calibration](calibration.md) uses a prespecified
  trigger budget and separate random draws. Its full result is pending.
* A temporary supervisor paused after five real trials, resumed with
  checkpoint six and closed cleanly. On the main store the user worker
  and dashboard were installed and bootstrapped with launchd at 18:18 UTC.
  Two starts returned the same PIDs. A temporary offline worker in a
  separate launchd unit restarted automatically after SIGTERM. All 46
  historical attempts, including one original retry, were preserved without
  new attempts. Verification returned no invalid artifacts. This is not a
  physical reboot or power-cut test.
* While the live trial ran, a new verified 18:18:44 UTC snapshot restored
  separately and reproduced its 24 calibration checkpoints and recipe
  byte-for-byte. The live study was already progressing beyond those files.
  Worker sampling began at 18:18:01 UTC. The 48-hour window, scheduled
  catalog interval, external storage recovery, resource-limit stress and
  multi-day unattended acceptance remain open. No wide search or publication.

## Schema 9 and recovery rehearsal · 2026-12-19 UTC

The original acceptance table is a historical baseline. The following
evidence supplements it.

* **Science (1–4, 23–24).** The isolated [TOI-270 test](multi.md)
  recovered c, d and b in successive passes over Sectors 3–5. The
  [TOI-2180 b test](single.md) recovered a single 22-hour dip centered
  1.34 minutes early on a 10-minute grid. Five further PDCSAP peaks and
  five further SAP peaks remain unresolved. The two series share pixels.
  No period was assigned. The [pilot error analysis](pilot_diagnostics.md)
  reproduced both discordant binary peaks. Expanding the allowed width
  did not resolve the physical interpretation. The original metrics stand.
  Ten original measurements remain grouped into four control signals.
  Stable group IDs and audited splits and merges now have tests. Discovery
  candidates, classification probabilities and survey error rates remain open.
* **Upgrade and restart (5–8, 15–16, 25–26, 31–35).** Verified the
  rehearsal migration from schema 8 with 443 pairs, 139 study file links
  and 46 job attempts intact. At 18:31:32 UTC the managed worker closed
  gracefully with 454 checkpoints on disk and in SQLite. Reinstalled the
  locked non-editable package, migrated, attached two archives with 14 and
  10 files respectively and verified all objects. At 18:31:35 both
  LaunchAgents were serving again. Calibration advanced beyond 454 with
  the original recipe. No original job reran. Package label 0.2.0, runtime
  revision `257bdc5`, all 41 installed code, schema, configuration and UI
  assets compared byte for byte.
* **Backups and recovery.** The scheduled 18:31:35 snapshot
  `backups/20261219T183135Z-e5043741` passed an isolated restore. The
  summary matched the saved boundary. All 454 reconstructed trial files and
  the recipe matched the producer's originals. The new
  [crash rehearsal](../scripts/check_calibration_restart.py) separately
  restored that snapshot, killed only its scratch supervisor after 455,
  and verified the replacement adopted the same writer. Observed 457
  trials after adoption, 458 after orderly closure and all 46 original
  job attempts unchanged. No live worker was killed.
* **Tests.** Using the control, paired, pilot, multi and single
  data settings in [installation](installation.md), the release suite passed 147 tests in
  27.39 seconds with a Starlette HTTPX deprecation warning. Chrome
  exercised both new figures and five tabs on a fresh restore. Read-only
  live checks found no page errors or overflow at 320, 390, 740, 850,
  940 and 1366 px. A synthetic unit test verified the final calibration
  download rejects incomplete and corrupt histories. Real completion
  remains pending.
* **Continuity (36).** The worker retains 14 days of detailed telemetry
  and logs aggregate closed 48-hour windows, including gaps. The current
  window began at 18:18 UTC. No extended stability pass or unattended
  reboot is claimed. The development calibration is enabled only on the
  two previously identified development hosts. This does not enable a survey.

## Expanded controls and exclusions · 2026-12-19 UTC

* The selected [variable star](variable.md) TIC 50745582 returned an
  unflagged 1.11847 d peak. The published 4.3742 d stellar rotation
  and the two prespecified multiples did not match. Detrending attenuated
  rotation. Blending remains possible. No negative label was assigned.
* The [instrumental catalog example](instrumental.md) TIC 387527558
  returned an unflagged 0.75470 d peak. It did not match the 3.62391 d
  catalog signal or either alias. One predicted window lacked retained
  samples. The rejection test is unresolved. Both new checks are
  standalone offline studies. They created no discovery records.
* [Host partition validation](partitions.md) reserves the 20 inspected
  study TICs and an additional catalog exclusion. Prospective development,
  calibration and evaluation lists are empty. The strict freeze check
  correctly refuses the draft. Unresolved aliases and blended sources
  still require human investigation.

## Portable recovery and final regression · 2026-12-19 UTC

* The [recovery kit](recovery.md#private-migration-kit) at
  `backups/kit-20261219T183135Z` occupies about 156 MiB. It covers the
  454-pair snapshot with source history through `33a7d08` and the standalone
  studies available at packaging, including the variable and instrumental
  controls. Its 416 inventory entries and manifest were verified. Manifest
  SHA-256 is `2b43055bf6e7a0da8a440f926fa179567b3f40303b293e83afe90185b4f78d75`.
  It is local to this Mac. No external backup drive was present.
* The first packaging rehearsal refused a numbered copy named `export 2.py`
  in the installed package. This and an additional later copy were identical
  to the tracked source. The verifier records numbered aliases only with an
  equal original hash. Divergent and unrecognized files fail the source
  test. No installed files were removed by this check.
* A separate checkout cloned from the packaged Git bundle installed with
  `uv sync --offline --locked --no-editable` using this machine's existing
  cache. Restored a fresh store, verified all objects and reconstructed
  calibration files. Recovered 45 completed jobs, four attached studies
  and the checkpoint at 454. With that isolated copy as the working
  directory, the following command passed **186 tests in 58.50 s** with
  no skips, two batman test-source escape warnings and one Starlette
  HTTPX deprecation warning.

```sh
EXOSEEKER_TEST_DATA=data EXOSEEKER_PILOT=results/pilot \
EXOSEEKER_PAIRED=results/paired EXOSEEKER_MULTI=results/multi \
EXOSEEKER_SINGLE=results/single EXOSEEKER_VARIABLE=results/variable \
.venv/bin/python -m pytest -q -rs
```

* A 390 px Chrome session requested another snapshot on a disposable
  restored worker with network synchronization disabled. A first assertion
  timed out after 12 seconds while System still showed the request queued.
  Both database events showed completion. On a fresh copy a check allowing
  the 15-second refresh interval observed two snapshots and verified both.
  This illustrates that the display can lag completion by one refresh.
* Both dependency locks, Ruff lint and format checks passed. Release gates
  remain open. No extended soak result or real completed calibration is
  inferred from the test suite. The installed services remained active
  throughout the isolated restoration.

## Completed development calibration · 2026-12-19 23:33 UTC check

* The [4,638 pairs](calibration.md#completed-run--2026-12-19-204601-utc)
  completed at 20:46:01 UTC. All checkpoint hashes and counts were
  independently checked. The dashboard download matched the final file.
  The automatic snapshot `backups/20261219T204605Z-4505f9a8` restored
  into a private temporary directory, passed verification and reproduced
  the same final JSON with all 4,638 trial records. Live integrity checks
  also passed. The earlier migration kit still represents trial 454.
* Both LaunchAgents were running. All 45 ordinary jobs were complete.
  The worker has no eligible backlog. The backup directory contains
  11 of 14 capped snapshots. Independent storage protection remains open.
* The first 48-hour window is in progress. At 23:33:09 UTC it contained
  126 samples with 32 missing two-minute slots in five gaps. Each gap
  overlapped a macOS maintenance sleep in the local power log between
  02:49 and 04:12 IST on December 20. The same worker instance sampled
  before and after each gap. No stability pass is claimed.
* Keep the campaign disabled. No performance advantage was established
  at a matched trigger rate. Next work requires fresh host partitions,
  further false-positive controls and the [remaining gates](next_steps.md).

## Validation deployment · 2026-12-20 00:03 UTC

**Running locally, validation only.** The original controls, the
[new return visits](return_visit.md) and their [alternate TLS](return_tls.md)
and [physical-fit](returns_fit.md) supplements are installed. The
[prospective assessment](prospective.md) is a separate 41-file study.
Its additional warning failed the frozen rule. The production flagging
logic remains unchanged. The earlier operational counts above are
historical. The [audit command](readiness.md) reads current evidence.

* Rehearsed the locked noneditable install and schema upgrades on private
  restores. Took maintenance snapshots at 23:55:17 and 23:58:20 UTC on
  December 19 before two graceful launchd restarts. Schema 13 now serves
  the dashboard and worker on the existing launchd definitions. The final
  installed pair started around 00:01:30 UTC. No automatic survey launch.
* Live inventory queries succeeded on the three returning hosts. Thirty-six
  new stage identities completed without repeating the original 45. All
  five catalog sources returned complete checks for nine reports. Four
  reports concern the same WASP-18 catalog conflict. An additional
  [sensitivity check](sensitivity.md) for WASP-18 Sectors 29 and 30
  completed via the local request API. The original BLS depth was
  1.00489635%, the alternate 1.00481711%. Its output digest was
  `2aaac19c066759bae2d2784266f76e17a60d615d8259ffec229e447c837ece33`.
* At 00:02 UTC the audit found zero integrity issues, 82 completed
  jobs, nine preprocessed products from four stars, 18 BLS/TLS detections
  in seven control groups and zero open jobs. Five validation studies
  and all 4,638 calibration pairs were available. No discovery candidates.
  The scheduled worker processed a dashboard backup request, creating
  `backups/20261220T000210Z-f25b1514` as snapshot 12 of 14. Two manual
  pre-upgrade snapshots are separate under `backups/maintenance`.
* Acceptance 1–4 remains bounded to the stated populations. Four of four
  new held-out planets matched. Only one of four test binaries matched
  and received the trial warning. The same warning affected WASP-121 b.
  The original rule flagged none of those four binaries. The [review
  of feasibility](../research/feasibility_report.md) remains provisional.
* Acceptance 5–35 has additional bounded evidence. A paginated MAST
  query and offline page-three restore produced the same digest. The
  first integration run failed on a string/integer TIC mismatch, fixed
  before live use. A paused request could not be claimed. Repeated requests
  shared one sensitivity job. Corrupt output stopped supplement export
  and a repair reproduced the digest without touching the primary jobs.
  No actual disk failure, power interruption or independent-media test.
* Acceptance 36 is open. At 00:02:10 UTC there were 141 samples of 1,440,
  four worker instances, 32 missing slots in five gaps, zero issue slots
  and zero integrity alerts. Review a closed interval after 2026-12-21
  18:18 UTC. A monitoring summary alone is insufficient to release.
* Final offline regression on quiescent copies of the nine-report store
  before manual follow-up used all real-data switches below. **309 passed,
  zero skipped in 105.73 s** with one FastAPI/Starlette test-client
  deprecation warning. Both uv locks, Ruff lint and format passed.
  Chrome checks passed against a private restore of the schema 13
  snapshot, including manual request queuing, campaign pause/resume,
  retirement cancellation, plots, exports, review persistence and mobile
  layout. A first browser assertion ran before the Studies view loaded.
  Waiting for its visible panel fixed that race. No browser test wrote
  to live human evaluations.

For the full regression, set `snapshot` to the December 19 23:58:20 UTC
maintenance snapshot path. Use local copies of all archived study results.
Two separate restores keep the immutable input tests isolated from SQLite
opens. This fixture predates the manual sensitivity request.

```sh
scratch=$(mktemp -d)
.venv/bin/exoseeker --root "$scratch/controls" restore "$snapshot"
.venv/bin/exoseeker --root "$scratch/visits" restore "$snapshot"
PYTHONPATH=src EXOSEEKER_TEST_DATA="$scratch/controls" \
  EXOSEEKER_RETURN_STORE="$scratch/visits" EXOSEEKER_RETURN_FIT_STORE="$scratch/visits" \
  EXOSEEKER_SENSITIVITY_STORE="$scratch/visits" EXOSEEKER_RETURN_TLS=results/returns_tls \
  EXOSEEKER_PILOT=results/pilot EXOSEEKER_PAIRED=results/paired \
  EXOSEEKER_MULTI=results/multi EXOSEEKER_SINGLE=results/single \
  EXOSEEKER_VARIABLE=results/variable EXOSEEKER_PROSPECTIVE=results/prospective \
  .venv/bin/python -m pytest -q -rs
```

## Recovery kit and clean environment · 2026-12-20 00:07 UTC

The first packaging attempt rejected an unexpected empty TLS `.lock`.
Recognize that one transient name only for the TLS return folder when
empty. A second attempt correctly refused divergent numbered source
copies in the installed environment. The earlier snapshot still passed
its data checks. Every canonical package file matched the checkout.
Preserved the old environment at
`backups/environments/20261220T000502Z/previous`. During a controlled
stop, rebuilt the environment offline from the lock and compared all
53 installed package files with source. Both launchd jobs returned,
with the same 82 completed jobs and no pending work. The mechanism
creating the numbered copies remains unknown.

The [new recovery kit](recovery.md#private-migration-kit) uses snapshot
`backups/maintenance/20261220T000518Z-dc59f3cf` and commit `9acf112`.
It includes all 36 prospective files and four pinned return light curves,
the TLS and physical-fit supplements and 4,638 mirrored calibration pairs.
Git clone from the local bundle, offline locked install, kit verification,
restore, verification, calibration export and comparison with the live
records all succeeded on this Mac. The job counts, reports, evaluations,
signals, campaign, studies and final calibration JSON agreed. A restored
copy has no running service. Both dependency environments passed uv
package compatibility checks. This does not assess vulnerabilities.

The live read-only audit at 00:07:03 UTC found zero integrity issues,
archive errors or recorded backup failures. The worker was available.
The 48-hour test remained open with 143 observed samples, five instances
and 32 missing slots. Chrome displayed all six workspaces at widths from
320 to 1,366 px without page errors or horizontal page overflow.
All 47 project and research Markdown files passed a local path check.
The regular backup directory has two slots remaining. The separate
maintenance snapshots and private kit are still on the same disk.

The restored checkout at `9acf112` passed **310 tests, zero skipped in
113.66 s**. Two BATMAN test-module escape warnings and the Starlette
TestClient deprecation remain. This used the kit's supplemental results
and the two pre-follow-up database fixtures described above. A subsequent
test-only revision `fc4e715` preserved unrelated sensitivity attempts
in the regression assertions. Its five tests passed against a private
copy of the actual restored 82-job database in 6.65 s. No application
source changed after the kit was built.

## 2026-12-20 UTC · Observatory interface

The [dashboard guide](dashboard.md) covers the quick switcher, linked
overview counts, event navigation and mobile run cards. The black theme,
local fonts and original artwork are in 9454b41, d4aa05d and f9024da.
Testing caught an overlap between the illustration and worker status and
clipped filters on narrow screens. Both were corrected before deployment.

* The dataset-backed source suite passed 310 tests with zero skips in
  106.75 s during this change. Two BATMAN escape warnings and a Starlette
  TestClient deprecation remain. Ruff, Node syntax checks and uv pip check
  passed. Final UI adjustments were exercised by the expanded Chrome test
  on a private restore of the 00:05:18 UTC maintenance snapshot. Nine
  reports, the navigation and theme checks, review writes, campaign
  actions, plot and ZIP exports and the responsive layout passed.
* Built an isolated locked offline installation. Checked the installed
  web files against the previous Git revision before refreshing only the
  frontend and its package inventory. Verified all 19 frontend files
  byte-for-byte over loopback against the packaged build. The worker and
  dashboard retained their process IDs, with 82 completed jobs and nine
  reports. The older offline kit predates the interface changes.
* Live Chrome read checks on port 8766 covered all six views at ten
  viewport widths from 320 to 1,366 px without horizontal page overflow
  or console errors. A separate read-only pass exercised the switcher,
  event navigation and both themes. Physical mobile devices, other browser
  engines and assistive technology remain untested. The validation scope,
  discovery gates and remaining [release work](next_steps.md) are unchanged.

## 2026-12-20 00:52 UTC · Scheduled snapshot capacity

All 12 timestamped snapshots verified. The [filing command](recovery.md#filing-older-local-copies)
moved the seven oldest into `backups/history/`. Each restored successfully
in a separate temporary directory with zero verification issues. The worker
then fulfilled a single dashboard backup request, yielding
`20261220T005201Z-fcc5f5f7` with 278 files and 186,547,287 bytes.
The restored store verified all 82 completed jobs. The live count now
reads 6/14 with zero failures. No copies were deleted. This leaves
eight scheduler slots and no protection against physical drive loss.
Five filing tests and five mirror tests passed, including interrupted
filing, collisions, damaged recent copies and restored contents. No
external disk was connected. Independent-device restoration remains open.

## 2026-12-20 UTC · Paired control audit and monitoring

* A [secondary analysis](calibration.md#post-hoc-audit-of-paired-sign-triggers--2026-12-20-utc)
  verified all 2,000 frozen sign decisions against the completed snapshot.
  The two methods triggered on the same draws only 6 times for WASP-18
  and 10 for WASP-4. Comparable trigger rates remain unproven. All nine
  focused tests passed with the real snapshot, including a small-sample
  coverage enumeration and failure checks. This study cannot promote
  either method.
* The [stability report](stability.md) distinguishes a fixed recorder
  window from a complete rolling uninterrupted interval. The 00:53:56 UTC
  read recorded 165 fully closed samples and 32 missed slots. Five worker
  identities were observed. The latest regular snapshot and four host
  inventories verified. Extended acceptance remains open.

## 2026-12-20 UTC · Further held-out controls

The [primary-shape experiment](../experiments/blind/protocol.md)
prespecified its test before acquiring photometry. The selection and
[host partition](partitions.md) were committed in e50ac1f before the
eight calibration inputs. The 8f1f445 cutoff preceded retrieval of the
16 evaluation inputs pinned in 64a3c69. All 24 original verified files
total 46,033,920 bytes. All 33 partition and cohort checks passed with
the private inputs, including exclusion of the 24 additional TICs and
available alternate identifiers. The operational worker has no access
to these as discovery targets. Until evaluated, the frozen rule remains
a hypothesis.

## 2026-12-20 00:55 UTC · Shape study evaluation

The [frozen comparison](blind_vetting.md) met its narrow condition with
one new matched binary warning and zero new matched planet warnings on
the 16 evaluation hosts. Each class had six matches in eight controls.
Five matched binaries received no warning and four hosts were unresolved.
The [input audit](blind_cohort.md) identified an implausible box depth
on a crowded field. Preserve all outcomes, prior failures and thresholds.
All 13 measurement and replay tests passed on the original inputs.
No rule was promoted. This standalone study is separate from the live
worker and needs its own preservation alongside the database snapshot.

## 2026-12-20 UTC · Control photometry audit

The [post hoc check](blind_cohort.md#repeatable-photometry-checks-on-the-original-cohort)
flagged three modeled minority-flux apertures among 24 controls. One
also had a nonphysical fractional depth and a negative window median.
Seven tests passed with original study inputs. The original disposition
and score are unchanged. The command-line pytest launcher initially
missed the repository root when collecting two new study modules.
Adding the checkout to pytest's import path allowed both launch styles
to collect the study tests. The dependency lock still passed offline
validation. No change was made to installed software.

## 2026-12-20 UTC · Recovery rehearsal and release checks

* Built a local private kit at `backups/kit-20261220T005201Z` from
  `20d5b20`. The 600-file manifest digest is
  `d9359799dada00af53d7719613efe158898b401a88fb033537c7080870dae4f0`.
  The 297 MiB kit contains all 63 pinned shape study files. A new
  private checkout from its Git bundle, offline installation, manifest
  verification, restore and integrity audit succeeded on this Mac.
  Both the control photometry audit and paired-trigger JSON were
  byte-identical. The restored store was never started as a service.
  This kit predates the separately staged packaging update.
* The [combined readiness command](readiness.md#separate-primary-shape-study)
  verified the two distinct warnings without adding targets to the worker.
  Missing or corrupted externally requested evidence fails explicitly.
  All 38 readiness and stability tests passed with the real study inputs.

## 2026-12-20 01:04 UTC · Package and regression evidence

Two [packaging advisories](advisories.md) relate to setuptools 80.10.2.
It remains installed in the historical environment. The separate
[84.1.0 staging path](installation.md#isolated-operations-environment)
passed dependency consistency, offline installation and restore checks.
A drain left all 83 attempts unchanged. No replacement of the live
environment took place.

The original and candidate test environments passed the same 393 tests,
zero skips, in 138.55 s and 205.87 s. Seven subsequent tests cover staging
and external evidence. All 400 collected cases were exercised across
those runs and focused follow-ups. The original run logged one Starlette
deprecation and the candidate additionally logged two BATMAN test-file
syntax warnings. Ruff lint and formatting, offline lock validation and
a local link check over 65 Markdown files passed. Check the [stability
record](stability.md) again after actual elapsed time. No discovery,
public announcement, remote submission or operational threshold change.

## 2026-12-20 UTC · Scientific Submission Centre

The [workspace](dashboard.md#scientific-submission-centre) covers all nine
completed reports on four known TESS controls. Ten checks distinguish
missing evidence, review items, present measurements and blockers. All
nine are blocked as new submissions. Four WASP-18 reports have conflicting
catalog labels. The three eclipsing-binary reports also withhold timing
projections. Only the two WASP-4 reports yield [stale illustrations](submission_checks.md).
Zero external actions or changes to scientific thresholds occurred.

* A [private case history](casebook.md) binds append-only decisions to a
  revision and verified evidence. An initial test omitted the required
  transaction and failed safely. The corrected nine-run rehearsal passed
  backup, restore and tamper checks. Timing replay changed an exact
  floating-point test to a tolerance check. Neither affected scientific
  inputs. [Draft packages](dossier.md) are local and omit private text.
* The historical locked environment passed 476 tests with zero skips in
  302.69 s with all existing real-data inputs configured. That run began
  during integration. A focused rerun of 83 tests on the final modules
  passed in 14.83 s, including the real snapshot, private drafts, stale
  writes and worker-revision kit checks. Each run emitted one Starlette
  HTTPX adapter deprecation warning. Ruff lint, formatting and offline
  lock validation passed.
* Chrome on a disposable restore of `20261220T005201Z-fcc5f5f7` passed
  all seven workspaces at five widths. Journal text stayed inert, unsaved
  drafts stayed with their own runs, and a competing edit required explicit
  reconciliation. Both archives excluded private test strings. Browser
  requests stayed local. No live test notes were created.
* All 69 [dashboard release](operations.md#dashboard-release-on-this-mac)
  files matched the committed source. Nine draft ZIPs passed preflight
  on an isolated port. The new [600-file kit](recovery.md#submission-centre-recovery-rehearsal)
  verified against both revisions. At 01:19 UTC the dashboard alone
  reloaded on localhost port 8766. The worker PID stayed 26496, with
  82 completed jobs, 83 attempts and no new journal tables. Verification
  with the new code returned zero invalid objects.
* A GET-only Chrome run checked the live release at 17 widths from 320
  through 1440 px, both themes, case navigation and draft download.
  All nine deployed packages passed ZIP integrity, checklist consistency
  and byte equality with each corresponding evidence download. The README
  image is from this release. Further work includes the independent
  storage, scientific validation and 48-hour gates in [next steps](next_steps.md).
  Full external case management remains unavailable.

## 2026-12-20 UTC · Repository and validation release preparation

The owner requested a service stop. At 04:21 UTC the CLI unloaded both
user services. A subsequent launchd check found neither job, both
previous PIDs had exited and port 8766 had no listener. Installed login
definitions remain. This ends the earlier 48-hour observation attempt.

The README and [gallery](gallery.md) show 15 actual views, including
two earlier experiments with different injection counts. The new
[diagrams](visual-methods.md) were checked against the actual stored
periods and calibration counts. A first offline capture omitted the
checkout root from the import path. Adding it allowed the dashboard to
render using a verified snapshot without binding a port. All additional
screenshots came from that session. No journal text was published.

GitHub Discussions, Issues and Projects are enabled. Four open tasks
are linked to a private validation roadmap and milestone. The Wiki setting differed
between REST and GraphQL. The Wiki Git remote was unavailable. The [index](README.md) organizes the documents
in Git. Dependabot alerts and security updates were enabled. Three alerts
reported setuptools at inspection. The proposed upgrade remained unmerged.
The historical lock has [two recorded upstream advisories](advisories.md).
The documentation workflow runs on manual request and has no results
from a hosted runner. Its command passed locally and rejected missing
links, a bad heading and malformed SVG in an isolated negative test.

Ruff lint, formatting and the offline lock check passed. The focused
suite ran 94 tests covering transit search, paired triggers, cases,
checks, drafts, the submission API and recovery kits using the trusted
00:52:01 snapshot for the real-data paths. All passed in 11.26 seconds
with one Starlette HTTPX adapter deprecation warning. The earlier full
476-test result is separate. No scientific algorithm or thresholds
changed during this documentation work.

The offline wheel build matched all 69 application files. A plain
requirements-based offline installation could not resolve cached Astropy.
Synchronizing the temporary source tree directly from its original
`uv.lock` succeeded. The standalone wheel installed without dependencies
over that environment. Dependency checks, first migration, verification
and status with zero workers passed. No service was started.

The private repository now links [the guide](README.md) from its About
section. GitHub returned 14 image elements in the rendered README,
including the wordmark and two figures. The [security policy](../SECURITY.md),
manual workflow and private project link were verified. The four issues
are in the [milestone](https://github.com/seedon198/exoseeker/milestone/1).
Three discussions cover [getting started](https://github.com/seedon198/exoseeker/discussions/6),
[a binary alias](https://github.com/seedon198/exoseeker/discussions/7)
and [study design](https://github.com/seedon198/exoseeker/discussions/8).
The three YAML issue forms passed local schema checks. The GraphQL
template list initially returned no entries for them. A Markdown replay
template provides a separate way to record a successful reproduction.

## 2026-12-20 UTC · Attribution and issue review

Added 19 issues to the four existing ones. Checked all 23 against the
[project board](https://github.com/users/seedon198/projects/1), validation
milestone and [roadmap](next_steps.md#github-handoff). Each was in Todo
with one priority. Seven were P1, twelve P2 and four P3. The new issues
contain 59 acceptance checks. All 58 links to versioned source paths
resolved against the v0.2.0 tag. These checks document work still open.
[Issue 9](https://github.com/seedon198/exoseeker/issues/9) tracks the
runtime review for three open setuptools alerts across two advisories.

GitHub identified the [custom license](../LICENSE.md) as Other. The remote
license and [citation file](../CITATION.cff) matched the committed blobs.
GitHub's rendered README included both links. The citation passed the
[CFF 1.2.0 schema](https://github.com/citation-file-format/citation-file-format/blob/1.2.0/schema.json)
in an isolated validator. The version, release URL, date and repository
matched the release and Git metadata. A local test wheel contained the exact
license text and both font notices. The existing tag and published assets
were left intact. Legal review and compatibility of any combined distribution
remain open. The GitHub sidebar was not inspected visually.

No runtime changes, new science runs or service restarts. Neither launchd
job was loaded and port 8766 had no listener at inspection.
