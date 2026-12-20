# Known issues and unresolved questions

See the [prioritized issue list](next_steps.md#github-handoff) for
the planned work, acceptance criteria and links to the affected code.

* The authorized scope is development controls. CAOM metadata is reconciled
  for four hosts. Only five original and four later [pinned products](return_visit.md)
  can run in the worker queue. The [paged inventory](inventory.md) and
  versioned scheduler serve explicit validation cohorts. No arbitrary
  population selection or automatic release promotion is enabled.
  Same-name upstream byte changes require reacquisition to detect.
* The main queue uses one strongest BLS peak, a median detrend and one
  quality policy. Separate [multi-planet](multi.md) and [single-event](single.md)
  experiments have one positive system each. Long periods, single events,
  multiple companions, TTVs and circumbinary systems still lack validation
  across a population. The [trial record](../experiments/README.md)
  shows a residual harmonic and mask sensitivity. A star with no catalogued
  planet cannot be labeled a negative. No calibrated thresholds or yield.
* [TLS](tls.md), [detrending](detrending.md), [model fits](fits.md) and
  [template subtraction](mask_comparison.md) are separate control experiments.
  Error bars are conditional. The [pilot](benchmark_pilot.md)
  matched and flagged only four of six binaries. The [post hoc diagnostics](pilot_diagnostics.md)
  cannot repair those scores. The [independent secondary warning](prospective.md)
  added one binary warning and one known-planet warning, failing the preset rule.
  A later [shape diagnostic](blind_vetting.md) met its limited criterion
  but warned on only one of eight assigned binary controls. Five matched
  binaries lacked warnings. The [photometry check](blind_cohort.md)
  identifies three crowded apertures in this study and one nonphysical
  depth. Neither diagnostic participates in the live worker.
  No calibrated rejection rate, automated source
  identification or astrophysical false-positive probability. Two development
  hosts under sign changes cannot establish a real survey false-positive rate.
* [Five-source checks](catalogs.md) use selected TICs. Host aliases,
  literature, false-positive lists and independent searches are incomplete.
  ADS required authorization in the probe. [Gaia](gaia.md) identifications
  are provisional. One [pixel follow-up](pixels.md) leaves blending unresolved.
* Review and notes attach to validation runs. [Signal grouping](associations.md)
  and audited splits and merges are limited to development signals. No
  discovery candidate population, calibrated ranking, remote authentication
  or automatic pixel follow-up. Requests cover only [one alternative median](sensitivity.md)
  and shared catalog checks. Use only on a trusted local account. Preserve experiment files
  separately if they have not been attached.
* One local worker. The [validation campaign limits](budgets.md) check CPU,
  memory and disk between jobs. Pacing covers campaign archive transfers.
  These limits cannot bound unrelated processes, memory within a job,
  legacy catalog requests or separate backup storage. A hung process
  or unresponsive kernel needs a supervisor. Directory sync uses POSIX
  facilities. Two macOS LaunchAgents were tested and later stopped on the
  development Mac. A fresh login after reboot, systemd installation, Linux migration,
  hardware loss, Windows, power cuts and multi-day uptime remain untested.
  Fresh installations may encounter macOS privacy restrictions.
* Current snapshots share the live disk. Its loss would affect both.
  The 14-snapshot cap suspends future scheduled copies until archival. No automatic
  cleanup of unique evidence, old orphaned objects or checkpoint history.
  Current startup hashes all complete files. Benchmark scaling before expansion.
* Dependency lock reflects one tested Mac. Review wheel licenses and updates,
  address the HTTPX deprecation and batman tests' syntax warnings, and
  review the [runtime inventory](advisories.md). The original installation
  retains two setuptools packaging advisories. A patched runtime has
  been staged separately. No automatic migration is active. Avoid concurrent
  environment changes. Divergent numbered Python copies appeared inside
  the former environment. Their cause is unknown. The clean environment
  matched all 53 packaged files at installation. Watch for recurrence.
  Keep virtual environments in a local unsynchronized directory on future
  installations. The recovery kit rejects divergent copies.
* The [submission centre](dashboard.md#scientific-submission-centre) handles
  pinned development controls only. Cases follow individual report IDs.
  There is no external upload, validation authority, remote account,
  automatic literature lookup, signed attestation or observing scheduler.
  Stale BLS extrapolations lack predictive uncertainty. The case journal
  stores plain text locally. Access is shared with the local user session.
  The worker's historical verifier does not audit the new case extension.
  Use the [updated verifier](operations.md#dashboard-release-on-this-mac)
  and preserve original downloads needed for future exact comparisons.
