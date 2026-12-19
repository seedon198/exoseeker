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
