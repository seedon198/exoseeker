# Prospective test of a repeated secondary eclipse warning

## Protocol frozen before new photometry · 2026-12-19 UTC

A warning asks for review. Its absence cannot validate a planet. No
discovery search, automatic rejection or operational threshold changes.
The [design](../config/prospective.json), [cohorts](../config/prospective_splits.json),
[selection](../experiments/prospective/selection.py) and [measurement
and decision code](../experiments/prospective/methods.py) freeze before
retrieving any new photometry. Internal commit order records chronology
without an independent timestamp.

**Question.** On eight evaluation hosts will the added diagnostic newly
flag at least one catalog-matched binary and newly flag zero matched
planet hosts? Require at least one matched planet to assess harm.
No adjustments or additional tests after unblinding. Report every
mismatch and missing check. One control changing status moves a class
fraction by 25 percentage points. Even four successes in four give a
[Wilson 95%](https://doi.org/10.1080/01621459.1927.10502953) lower bound
of only 51%, before selection or shared systematics. If exactly 20% of
independent binary hosts could benefit, the probability of any benefit
in four would be 1 − 0.8⁴ = 59%. This is a stress test with insufficient
power for a claim of efficacy or equivalence.

### Selection and resources

* Sources accessed 2026-12-19 UTC. Reuse the original pinned
  [TESS-EBs v1.0](https://archive.stsci.edu/hlsp/tess-ebs) catalog
  (Prša et al., released 2022-06-29) as metadata only. Take signal 1,
  LCF source, Sector 1 observed. Join [NASA TOI](https://exoplanetarchive.ipac.caltech.edu/docs/API_TOI_columns.html)
  rows labelled TFOPWG FP with periods from 0.8 through 6 d by TIC
  and period agreement better than 0.2%. Remove reserved hosts and any
  matched [NASA Planetary Systems](https://exoplanetarchive.ipac.caltech.edu/docs/API_TD_columns.html)
  hosts. All six remaining are retained. Use EB ephemerides with bjd0
  interpreted as BTJD under the [documented assumption](scientific_methods.md).
  The TOI match supports a false-positive disposition. A period-only
  join after host identification can still confuse different events.
  These sources may share TESS photometry.
* Choose six PS controls across short-period giants and smaller planets.
  The named query for pi. Men c returned no row. WASP-100 b joined
  the sample before the freeze. Apply the original pilot PS rule,
  latest row update then lexicographically last reference with period,
  midpoint and explicit BJD-TDB. Individual ADS URLs and dates, full
  TAP queries and source hashes are in the design. One batch
  [CAOM](https://mast.stsci.edu/api/v0/invoke) query verified all 12
  named targets. Use the first public two-minute SPOC sector per TIC.
* Apply the [host exclusions](partitions.md), including all 12 pilot
  stars as development. Check catalog positions within this study for
  pairs closer than 120 arcsec. No such pairs. Aliases and available
  DR3 IDs enter the split check. No proper-motion propagation, binary
  Gaia join or full aperture audit. Different TICs cannot rule out blends.
  Draw two calibration hosts uniformly without replacement from each
  class of six in ascending TIC order using Python Random(20261219),
  EB first. Retain the other four per class for evaluation. Equal host
  weights within each selected class. Class membership and sector are
  strongly associated. This purposive frame has no survey weights.
* Use one numerical thread and one download at a time. Maximum 2.5 MiB
  per file, 30 MiB total FITS. Refuse changed bytes, incomplete results
  and failed identity or HDU checks. Pin calibration inputs before
  measuring. Freeze its cutoff before acquiring evaluation photometry.
  Pin evaluation bytes before measuring. On acquisition or pipeline
  failure stop with the cohort incomplete. Retry the same file only.
  Never replace a host or omit a failed outcome.

### Paired comparison

The [pilot exceptions](pilot_diagnostics.md) motivate a lower secondary
ratio with additional repeatability checks. Replaying local windows
on pilot TIC 9727392 found six positive decrements and a median ratio
0.057 relative to primary depth. The ambiguous TIC 25078924 had only
14 positive windows in 28. Both examples are development evidence.
[Kunimoto et al. 2025, published October 24](https://doi.org/10.3847/1538-3881/ae070a)
motivate secondary-event vetting with safeguards for planetary
occultations. Our thresholds and procedure are local design choices.
The comparison is against the original pilot flags only.

1. Run the exact [pilot search and flags](../src/exoseeker/science.py)
   on one sector per host, one strongest BLS peak, no SNR selection.
   The software receives no labels for measurement. Save all blind
   results in each cohort before its comparison against references.
2. For each predicted half-phase center measure a median flux in
   ±0.5 fitted widths. Subtract it from the mean of two shoulder medians
   at distances 0.75–1.5 widths on either side. Require eight cadences
   per region, at least four supported windows, positive primary depth
   and width below one quarter period to avoid primary overlap.
3. Require at least 80% positive decrements and a median at least three
   times a working noise scale. Multiply the larger of 1.4826 times
   event MAD and median formal event error by √(π/(2N)) for N windows.
   Formal event errors propagate per-cadence variances through each
   median using the independent Gaussian approximation π/2 times
   the variance of the mean, with squared shoulder weights 1/4 each.
   The floor discourages spurious high contrast from very few events.
   This heuristic ignores inter-event covariance and trial selection.
   It is not a calibrated significance. Score coherent windows by
   median decrement divided by primary box depth, other measured cases
   zero. Unsupported checks remain null.
4. For both arms require three sampled events, period agreement within
   0.2% and endpoint timing at the first and last sampled centers.
   For planets require the fundamental and offsets ≤20 min. For EBs
   allow half, fundamental and double periods and offsets ≤60 min
   from phase 0 or 0.5. A fixed limit avoids rewarding broad boxes.
   Eccentric secondaries and evolving ephemerides may fail this rule.
5. Use the larger of 0.03 and all available matched, previously
   unflagged calibration planet scores as the cutoff. Add a warning
   only when the score strictly exceeds this cutoff. Calibration EBs
   provide a descriptive check. No tuning from them. Compare original
   versus augmented flags on the same detections. The primary outcomes
   are matched EBs flagged and matched planets unflagged, divided by
   all hosts per class. Give Wilson intervals and paired changes for
   each. Unmatched signals are unresolved. No population inference,
   multiplicity-adjusted significance, survey false-positive rate or
   claim of independent confirmation.

## Outcome · 2026-12-19 UTC

**The proposed rule failed its prespecified test.** It added a warning
to TOI-183.01 and another to WASP-121 b, a known planet. Leave the live
rule unchanged. All 12 hosts have now been inspected and must be excluded
from future independent calibration and evaluation.

The design and code were committed at `a868e3a`. The calibration products
and offline runner were pinned at `740da19`. Calibration finished at
23:46:58 UTC. Both matched planets had supported measurements and neither
met the coherence rule, giving scores of zero. The floor of 0.03 therefore
became the [frozen cutoff](../config/prospective_cutoff.json) in `64455e2`.
Evaluation acquisition followed, pins were committed at `9f3c8a1` and
measurement finished at 23:47:35 UTC. All 12 FITS files passed verification
and totaled 23,532,480 bytes. Combined measurement time was 10.98 s,
excluding download and verification. Data releases were 42 for Sector 1,
46 for Sectors 7–9 and 73 for Sector 14. Each result records PROCVER.

### Calibration, descriptive only

Both planets matched and remained unflagged, 2/2 (Wilson 95% 34–100%).
Both binary ephemerides matched and neither was flagged in either arm,
0/2 flagged (0–66%). Both had negative median half-phase decrements.
Calibration outcomes are excluded from the following evaluation totals.

| Control | Sector | Reference d | Peak d | Primary windows | Supported opposite windows | Flags before → after |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| WASP-100 b | 1 | 2.84938224 | 2.84923295 | 8 | 8 | none → none |
| GJ 357 b | 8 | 3.93062300 | 3.93093865 | 5 | 5 | none → none |
| TOI-189.01 | 1 | 2.19405167 | 2.19411863 | 12 | 11 | none → none |
| TOI-632.01 | 1 | 1.55208209 | 1.55147639 | 18 | 17 | none → none |

### Untouched evaluation cohort

Both rules used identical primary detections and ephemeris matching.
All nearest periods were fundamentals. The paired changes are one
newly flagged match per class. Intervals in parentheses are descriptive
95% Wilson intervals conditional on an independent binomial model.

| Outcome, all four hosts of each class retained | Original | Augmented |
| --- | ---: | ---: |
| Planets matched | 4/4 (51–100%) | 4/4 (51–100%) |
| Planets matched without a warning | 4/4 (51–100%) | 3/4 (30–95%) |
| EB ephemerides matched | 3/4 (30–95%) | 3/4 (30–95%) |
| EBs matched with a warning | 0/4 (0–49%) | 1/4 (5–70%) |

| Control | Sector | Reference d | Peak d | Primary windows | Supported opposite windows | Flags before → after |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| WASP-121 b | 7 | 1.27492476 | 1.27491149 | 18 | 18 | none → repeated decrement |
| HAT-P-11 b | 14 | 4.88780228 | 4.88724329 | 4 | 6 | none → none |
| WASP-19 b | 9 | 0.78883960 | 0.78884568 | 29 | 27 | none → none |
| WASP-43 b | 9 | 0.81347407 | 0.81348085 | 26 | 27 | none → none |
| TOI-183.01 | 1 | 3.43080109 | 3.43056489 | 8 | 8 | none → repeated decrement |
| TOI-219.01 | 1 | 4.46175341 | 4.46170803 | 6 | 6 | none → none |
| TOI-184.01 | 1 | 4.81707624 | 4.81662327 | 6 | 3 | none → none, check unsupported |
| TOI-258.01 | 1 | 3.19042884 | 3.19103127 | 7 | 8 | none → none, ephemeris unresolved |

* TOI-183.01 had eight positive decrements in eight windows with a median
  of 692 ppm, 8.28% of its primary depth. WASP-121 b had 15 in 18 and
  549 ppm, 3.66% of its primary depth. Both crossed the cutoff. A
  [published TESS phase curve of WASP-121 b](https://doi.org/10.3847/1538-3881/abd8d2)
  (Daylan et al., 2021-02-19, accessed 2026-12-19 UTC) models a secondary
  eclipse of this planet. Our simple decrement includes any baseline
  curvature. It cannot identify the eclipsed body or measure its emission
  in isolation.
* TOI-219.01 had a median decrement 9.44% of primary, with five positive
  windows in six. Its contrast of 2.25 fell below three.
  TOI-184.01 lacked the fourth supported window. Missing coverage
  is inconclusive. TOI-258.01 failed the EB timing test despite period
  agreement. Its first and last offsets were +80.03 and +86.10 min.
* No threshold was revised. Testing physics-based occultation models or
  pixel localization on new data would require a fresh design and split.
  These particular FP controls were already selected as transit-like
  objects by a survey. Their weak response to simple binary flags cannot
  be extrapolated to all binaries.

### Post hoc source audit

The [offline audit](../experiments/prospective/audit.py) reconstituted
selection from all four CSV snapshots and the original CAOM inventory,
then verified every measurement against its FITS identity and report.
Checking the two endpoints against the alternative TOI reference at the
fundamental, treating its listed BJD as directly comparable, gave −3.04
and +5.77 min for TOI-258.01. All six TOI comparisons were within 14 min.
The conflicting TOI and EB timing illustrates dependence on the selected
ephemeris. Keep the preregistered EB result unresolved.

EB coordinates agree with FITS header coordinates to the printed
precision. Planet coordinates differ by up to 15.50 arcsec for GJ 357.
Applying 15.5 years of the FITS header proper-motion components as a
tangent-plane check reduced all six planet residuals below 0.001 arcsec.
This consistency check does not establish independent astrometric
accuracy, isolation or the physical origin of a flux variation.

## Replay

Use the locked checkout. The [four calibration pins](../config/prospective_calibration_pins.json)
and [eight evaluation pins](../config/prospective_pins.json) constrain access
to the original bytes. The two acquisition commands verify cached files and
only download missing FITS. Omit those commands for a fully offline replay
with the supplied cache. Use an empty output directory for new measurement
records. The evaluation command first rebuilds or verifies calibration.

```sh
export PYTHONPATH=src OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
.venv/bin/python -m experiments.partitions config/prospective_splits.json --require-frozen --protocol config/prospective.json
.venv/bin/python -m experiments.prospective.acquire calibration
.venv/bin/python -m experiments.prospective.acquire evaluation
.venv/bin/python -m experiments.prospective.run evaluation --output results/prospective/replay
```

Preserve the 36 original files in `results/prospective` with this checkout.
The audit and real-data test below need those snapshots, including the
four catalog tables with their URL sidecars and two CAOM JSON files.
The FITS retriever cannot reproduce a changing external catalog. The
audit checks exact original report hashes. A fresh run carries distinct
completion times and elapsed times.

```sh
.venv/bin/python -m experiments.prospective.audit
EXOSEEKER_PROSPECTIVE=results/prospective .venv/bin/python -m pytest -q tests/test_prospective.py
```

Eight tests passed in 13.02 s with the original archive. Independent
replay reproduced every primary signal and local window measurement.
A second run reused all checkpoints. A deliberately corrupted scratch
record failed verification. The [audit script](../experiments/prospective/audit.py)
pins both original reports. The evaluation SHA-256 is
`7d322b8fc40bda62c8f30c2fb60115eff7502a5534d06df624d9f6c4dd13415f`.
