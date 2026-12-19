# Held-out TESS pilot v1

## Frozen design · 2026-12-19 UTC

This preliminary **validation** compares a label-blind search with 12
external catalog ephemerides. Fix [names, inputs, split, source URLs,
snapshots and settings](../config/pilot.json) in Git before acquiring
any pilot light curves. These targets are held out from development
TICs 8989778, 9054370, 100100827 and 402026209. No calibration sample
is used here. On opening these results, retire these twelve hosts from
future independent method evaluation. This is an internal pre-registration
by commit order without an external timestamp.

### Selection before photometry

* Six purposively selected planet hosts spanning WASP-5 b, WASP-6 b,
  WASP-62 b, HD 219666 b, HD 15337 b and L 98-59 c. This includes
  larger transits and challenging smaller planets in multiple systems.
  Use the first public two-minute sector among 1–3 and one preselected
  planet per TIC. Select the most recently updated [NASA PS](https://exoplanetarchive.ipac.caltech.edu/docs/API_TD_columns.html)
  row for each named planet containing period, epoch and the exact
  BJD-TDB label. Break ties by lexicographically last reference string.
  Reference publication links, dates of row updates, [TAP](https://exoplanetarchive.ipac.caltech.edu/docs/TAP/usingTAP.html)
  queries and response SHA-256 values are frozen with the inputs.
* Six EB controls from [Prša et al. 2022, MAST TESS-EBs v1.0](https://archive.stsci.edu/hlsp/tess-ebs)
  ([data DOI](https://doi.org/10.17909/t9-9gm4-fx30)). Select signal 1,
  light curve file source, Sector 2 included, period 0.6–6 d inclusive,
  ascending numeric TIC, excluding development stars. Remove any PS
  host before taking six. The fourth eligible TIC 25155310 was
  excluded because it hosts WASP-126 b with the same period. The
  [TOI table](https://exoplanetarchive.ipac.caltech.edu/docs/API_TOI_columns.html)
  lists it as KP and TIC 9727392 as FP. PS or TOI absence cannot
  authenticate a binary. Interpret tabulated bjd0 as BTJD under the
  documented [time convention and caveat](scientific_methods.md).
* Verify filenames against [MAST sector manifests](https://archive.stsci.edu/tess/bulk_downloads/bulk_downloads_ffi-tp-lc-dv.html)
  read as text. Use only [SPOC two-minute light curves](https://heasarc.gsfc.nasa.gov/docs/tess/data-products.html).
  Each raw product must pass the existing full padded FITS checksum,
  identity and time checks. Record exact SHA-256 before analysis.
  Restrict to one serial download at a time, one file per TIC, 4 MB
  each, at most 48 MB of unique FITS, ≥1 GiB free space. One serial
  BLS search per host, estimated 2–5 seconds per host from initial
  controls. No pixel data or additional targets. Failed acquisitions
  remain pending. Never substitute a host or omit a negative outcome.

### Frozen end points

1. For every input, run the exact [development preprocessing, BLS and flag
   code](../src/exoseeker/science.py), with no references passed into
   these functions. One highest-likelihood peak per target over 0.5–8 d.
   Flags are odd/even mismatch, strong half-phase dip, deep eclipse or
   fewer than three sampled events. Preserve all flags with the peak.
   No threshold on SNR. Record each blind result before scoring any.
   Catalog choices are visible to the analyst. Only the software's
   measurement and flagging pass is blinded.
2. An ephemeris match requires at least three events with three or
   more samples each. Require relative period error ≤0.002 and
   agreement at **both** the first and last measured event. For planets
   allow the fundamental only and ≤20 min from a reference center.
   For EBs allow half, equal and double periods and residuals within
   one fitted width of either eclipse at phases 0 and 0.5. Preserve
   aliases separately. These intentionally different association rules
   follow the initial control tolerances. Neither depth nor duration
   recovery is claimed. Eccentric secondaries may be missed.
3. Report matched and matched-without-flags counts among all six planets.
   Report matched and matched-with-flags counts among all six catalog
   binaries. Report unflagged fraction among matched binary peaks as
   a diagnostic of leakage. An unmatched peak is unresolved and never
   a successful rejection. A flag only triggers investigation.
   No changes to live cuts follow from the pilot.
4. Report [Wilson 95% score intervals](https://doi.org/10.1080/01621459.1927.10502953)
   per host as descriptive binomial uncertainty. For six independent
   Bernoulli observations even 6/6 gives a lower bound near 0.61.
   A planning calculation for a 0.05 half-width at proportion 0.5
   gives about 385 independent hosts per class by the normal approximation
   before accounting for selection or clustering. Here we test execution
   and failure modes only. Purposive selection, shared sectors and
   catalog labels derived partly from these data preclude survey
   completeness, precision or general false-positive rate estimates.

## Results · 2026-12-19 UTC

The design and immutable selection were committed as `0789256`. The
[12 SHA-256 pins](../config/pilot_pins.json) and [retriever](../experiments/pilot/fetch.py)
followed in `9de29a6`. The blind [measurement and scoring code](../experiments/pilot/run.py)
was committed as `decd195` before execution. The 12 downloaded files
totaled 24,117,120 bytes and passed all checks. The sources were STScI
public S3 objects corresponding to public MAST CAOM inventory and sector
manifest entries. DATA_REL was 42 on all twelve. PROCVER was
spoc-5.0.10-20200904, spoc-5.0.11-20200915 and spoc-5.0.20-20201120 for
sectors 1, 2 and 3 respectively.

| Outcome | Count | 95% Wilson interval |
| --- | ---: | ---: |
| Matched planet ephemeris | 6/6 | 61.0–100% |
| Matched planet without a flag | 6/6 | 61.0–100% |
| Matched EB ephemeris including allowed aliases | 5/6 | 43.6–97.0% |
| Matched EB with a flag | 4/6 | 30.0–90.3% |
| No flag among matched EB peaks | 1/5 | 3.6–62.4% |

Every row is a known, preselected control. Periods are days. The reference
window test uses the full values, before rounding. The peak on the unresolved
host has no binary flag. No result in this table is a new candidate.

| Control | Sector | Reference | Measured | Events | Depth (%) | Assessment |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| TIC 9209932 signal 1 | 2 | 3.52253287 | 3.52371761 | 8 | 0.2269 | EB flagged |
| TIC 9727392 signal 1 | 2 | 4.53456793 | 4.53425412 | 6 | 2.0660 | EB unflagged |
| TIC 25078924 signal 1 | 2 | 0.90438268 | 0.90000207 | 29 | 4.3277 | EB unresolved |
| TIC 30313682 signal 1 | 2 | 5.72736740 | 2.86404693 | 10 | 10.8980 | EB flagged (half-period) |
| TIC 31796120 signal 1 | 2 | 1.99418985 | 0.99712056 | 26 | 20.5938 | EB flagged (half-period) |
| TIC 31850842 signal 1 | 2 | 2.31981442 | 2.31992089 | 10 | 21.7004 | EB flagged |
| HD 15337 b | 3 | 4.75642000 | 4.75440819 | 4 | 0.0300 | planet unflagged |
| WASP-62 b | 1 | 4.41193897 | 4.41202993 | 6 | 1.2517 | planet unflagged |
| WASP-5 b | 2 | 1.62842997 | 1.62835459 | 15 | 1.2085 | planet unflagged |
| WASP-6 b | 2 | 3.36100215 | 3.36113399 | 7 | 2.0942 | planet unflagged |
| HD 219666 b | 1 | 6.03446800 | 6.03551693 | 4 | 0.1511 | planet unflagged |
| L 98-59 c | 2 | 3.69067160 | 3.69080307 | 6 | 0.1605 | planet unflagged |

* **TIC 9727392 is the important false pass.** Its 4.53425412 d peak
  matched this EB ephemeris. The TOI 236.01 row in the NASA snapshot
  independently records a disposition of FP at 4.5344510 d. The evidence
  sources may share data. The 2.066% box was below the depth warning.
  Odd and even depths were 2.058% and 2.074%. The half-phase depth of
  0.109% was below 20% of the primary. No existing flag fired despite
  a white-noise SNR near 250. Keep such peaks for external checks.
* TIC 25078924 missed the period criterion by returning a peak about
  0.48% short of the reference period. Its fitted width reached the
  5-hour search boundary. The cause is unresolved. Two other EB peaks
  matched half-period aliases and tripped both depth and odd/even flags.
* HD 15337 b had a first-event offset of 18.73 min, close to the 20 min
  cutoff. Its fitted box depth was 0.0300%. Recovery in this one sector
  cannot establish a survey depth limit. No tuning followed these results.

The first pass finished at 18:08:10 UTC. The sum of per-host reading,
detrending, BLS and flagging times was 11.64 s on the local M2, excluding
acquisition and separate input verification. A second pass reused all 12
records. The SHA-256 of the original report was
`969bc28ff774a27864e7c7f7d81ab1ca683e411a9c7d6a1af75118f6a4124817`.
[Eight tests](../tests/test_pilot.py) passed in 2.12 s with the real pilot
files enabled, including a fresh measurement on one planet and one EB
with exact equality of the signal dictionaries. The source audit derived
the twelve labels and selected reference epochs again from the five
pinned catalog tables. Ruff checks passed.

### Access limitations

Access date for all catalogs and products was 2026-12-19 UTC. The first
PS TAP query with explicit non-null predicates returned HTTP 403. The
listed TAP URL succeeded without these predicates. Missing epochs were
filtered locally. Three CAOM inventories timed out before successful
retries. The extra TOI lookup for the replacement binary TIC 31850842
timed out including a smaller query. The PS check succeeded. Its TOI
status remains unknown in this snapshot. No TOI completeness is assumed.
The named planet sample was chosen from metadata before inspecting flux,
without randomization. The host split uses TIC identifiers. Source
contamination, additional signals in those stars, data gaps, aliases and
catalog error can all affect identification.

## Reproduction

Use the locked checkout at `decd195` for the original settings. With
the [locked environment](installation.md), from the repository root run

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
.venv/bin/python -m experiments.pilot.fetch
.venv/bin/python -m experiments.pilot.run
```

The first command verifies existing inputs and fetches only missing pinned
FITS. The second is offline. Both default to `results/pilot`. Use the
runner's `--output` with a fresh directory for an explicit fresh replay.
The runner checks the source, environment, catalog selection and input
identities. It resumes from complete measurement JSON files, refuses a
different recipe and derives an immutable report plus digest. Wall times
and completion timestamps will vary. Compare the scientific fields on
new runs. No injection, candidate promotion, operational job or threshold
update occurs. Preserve the report, blind records, raw observations, five
source tables and protocol together.

For the full reproduction tests, use the original archive including the
five pre-run CSV tables besides the FITS and JSON files. The FITS retriever
does not replace changing catalog responses. The frozen protocol embeds
the selected labels and URLs for readers without the original snapshots.
To exercise source reconstruction and replay on those original files, run

```sh
EXOSEEKER_PILOT=results/pilot .venv/bin/python -m pytest -q tests/test_pilot.py
```

These 12 hosts now belong to the inspected pilot. Future performance claims
require fresh host partitions, explicit contamination checks, broader
impostor classes and fixed thresholds at matched false-alarm budgets.
