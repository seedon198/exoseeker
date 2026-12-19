# Known issues and unresolved questions

* The authorized scope is development controls. CAOM metadata is reconciled
  for four hosts. Only the five exact pins can run. Same-name upstream byte
  changes are detected on reacquisition only. There is no general survey
  cursor, release promotion, target prioritizer or campaign manager.
* One strongest BLS peak, one median detrend and one quality policy. Long
  periods, single events, multiple companions, TTVs and circumbinary
  systems are outside the validated domain. The [trial record](../experiments/README.md)
  shows a residual harmonic and mask sensitivity. A star with no catalogued
  planet cannot be labeled a negative. No calibrated thresholds or yield.
* [TLS](tls.md), [detrending](detrending.md), [model fits](fits.md) and
  [template subtraction](mask_comparison.md) are separate control experiments.
  Error bars are conditional. No independent validation of binary rejection,
  automated source identification or astrophysical false-positive probability.
* [Five-source checks](catalogs.md) use selected TICs. Host aliases,
  literature, false-positive lists and independent searches are incomplete.
  ADS required authorization in the probe. [Gaia](gaia.md) identifications
  are provisional. One [pixel follow-up](pixels.md) leaves blending unresolved.
* Review and notes attach to validation runs. No candidate population,
  merge/split audit, calibrated ranking, remote authentication or automatic
  follow-up. Use only on a trusted local account. Preserve experiment files
  separately if they have not been attached.
* One worker recommended. Memory and disk checks are between jobs. No CPU,
  byte-rate, total archive or host-wide quota enforcement. A hung process
  or unresponsive kernel needs a supervisor. Directory sync uses POSIX
  facilities. Actual launchd login, systemd installation, Linux migration,
  hardware loss, Windows, power cuts and multi-day uptime remain untested.
  Detached service startup may encounter macOS privacy restrictions.
* Snapshot cap suspends future scheduled copies until archival. No automatic
  cleanup of unique evidence, old orphaned objects or checkpoint history.
  Current startup hashes all complete files. Benchmark scaling before expansion.
* Dependency lock reflects one tested Mac. Review wheel licenses and updates,
  address the HTTPX deprecation warning, and run a dependency security audit
  before wider deployment. Avoid concurrent environment changes.
