# ExoSeeker feasibility assessment

**2026-12-19 UTC · preliminary review · discovery on hold**

Proceed with bounded TESS **validation**. The most valuable immediate experiment is to measure how much combining two adjacent sectors improves weak-transit recovery at a fixed false-alarm budget. Its result is useful even if no new object is found. No campaign has been selected for production, authorized or launched.

[Survey evidence and ranked risks](research_gaps.md) show both published recoveries of overlooked companions and strong competing searches. SPOC and QLP already perform joint searches. Hidden Gems and Tschudi directly address companions, while RAVEN and T16 expand the cross-match burden beyond TOIs. This evidence supports testing for residual sensitivity. It does not establish a new population, an unsearched target list, a discovery yield or an improvement over NASA. The review covers selected primary sources and retains open questions. See the [pipeline comparison](pipeline_comparison.md), [literature](literature_review.md) and [archive assessment](catalog_coverage.md).

## Three falsifiable hypotheses

These are proposed prospective tests under the [selection protocol](target_selection_strategy.md). The numerical margins are practical goals for review before calibration. None has passed. The current known-object tests and their actual settings belong to [implementation status](../docs/implementation_status.md), outside this proposed experiment.

**A — Joint periodic search.** On cohort A, for injected periods 2–8 d and planet-to-star radius ratios 0.010–0.025, joint BLS will improve the host-weighted recovered fraction by at least **5 percentage points** over running BLS independently on each sector and taking the union. Use sector-wise identical detrending, search 1–10 d and 1, 2, 3, 4 h durations. Compare the maximum over both individual searches against the maximum of the joint search using separately calibrated thresholds. Count each injection once. A union success requires a correct recovery in at least one sector. Also report the subset for which both methods have at least three observable events to isolate coherence from extra window coverage.

**B — Residual search at known hosts.** On cohort B, subtract an exposure-integrated fit of known transits in normalized flux, compared with masking each known mid-time ±0.75 published durations. Fit only the known components under the same external constraints and baseline treatment. Search the remaining data with A's joint grid. For injections at 2–8 d, radius ratios 0.010–0.035, with at least one observable injected mid-time inside a known mask, predict **≥5 percentage points** more recovery from subtraction. Determine overlap from injection truth before scoring. Also report the overlap prevalence and unconditional recovery. A loss outside overlaps can defeat the case for deployment. Exclude neither period commensurabilities nor subtraction failures from the denominator.

For A and B require three observable events in the searched window, a surviving peak within 0.2% of the true period, and predicted mid-times within half a true duration at both first and last observable events under a consistent integer cycle assignment. Include draws lacking three events as misses in unconditional recovery. Record half/double and other aliases separately. If the unmodified observation passes the same scoring rule at the injected ephemeris, mark that trial confounded and count it as a miss in the primary endpoint. Report the confounded fraction.

**C — Long-period alias resolution.** On cohort C, inject periods 30–100 d and radius ratios 0.04–0.10. Condition the primary analysis on exactly one observable event in each of visits one and two and successful detection of both. Compare the fraction assigned **one correct alias** before and after opening the third visit. Predict **≥10 percentage points** more correct unique assignments, with the one-sided 95% upper confidence bound on erroneous unique assignments ≤5% of the conditioned sample. Report attrition and unconditional fractions separately.

Enumerate periods Δt/n within a wider 20–150 d search, propagating timing errors, as in the alias argument of [Hawthorn et al. 2024-01-29](https://doi.org/10.1093/mnras/stad3783) and [Bass & Fabrycky 2025-05-09](https://doi.org/10.3847/1538-3881/adcac6), accessed 2026-12-19. Freeze the event filter, transit-time tolerance and rejection rule before opening visit three. Keep aliases that predict events in gaps. Penalize missing events only where local injection tests demonstrate adequate recovery after timing uncertainty. Score the integer cycle count against concealed truth. A single surviving alias inside the search bounds remains conditional on them. A lone event receives no point period.

## Decision criteria

* Fit methods on development hosts. On independent calibration hosts set each arm's threshold to target a provisional **1% per-host noise trigger rate** over its entire search. Freeze algorithms, manifests, threshold rules, costs and primary endpoints before opening the held-out sample. For C calibrate the full event-pairing and prediction procedure on control visits. A false event and an incorrect alias are separate errors.
* Report held-out rates with uncertainty. Require the paired difference in noise trigger rates to lie within ±0.5 percentage points by a 95% equivalence interval, and separately bound survival of labeled impostors against a predeclared review budget. Insufficient control precision leaves the comparison unresolved. Thresholds never move in response to held-out results.
* Estimate paired recovery changes with host-level, stratified cluster resampling, keeping all injections per host together. Also check clustering by observing sector and camera. Prespecify a minimum independent host count using development variance and simulated power, and use simultaneous two-sided 98.33% intervals for the three main gains (Bonferroni family level approximately 5%). A lower bound above the practical margin supports the gain. An upper bound below it rejects that margin. Otherwise report inconclusive. Check sparse errors with exact binomial bounds on independent host-level outcomes, counting any error per host conservatively. Never treat repeated injections as independent stars.
* Small pilots cannot certify rare-error targets. Even with zero triggers on n independent, comparable controls the one-sided 95% binomial upper bound is 1 − 0.05^(1/n), obtained by solving (1 − p)^n = 0.05. It first falls below 1% at n = 299. This illustrates scale for one rate only. A paired equivalence claim requires its own power calculation.
* No uncontrolled search if these tests fail. Publish internally a sensitivity map with denominators, a release-to-release audit, a catalog alias audit or negative constraints conditional on the sampled hosts. Retire unsupported methods or preregister a new study with fresh held-out targets.

## Computational feasibility

On the local Apple M2, 8 GiB RAM, macOS 26.7.2, one CPU process, Python 3.12, Astropy 8.0.3 and NumPy 2.5.5, a **synthetic timing-only** test on 2026-12-19 used 4,096 sampled trial periods per call. These are real wall-clock measurements on artificial noise, with no scientific output retained. Model, period grid and input creation were excluded from the timer. Times vary with load. No GPU was required.

|Nominal span|Samples|Full grid periods|Three calls, s each|Projected full kernel, s|Process peak MiB so far|
|---|---:|---:|---|---:|---:|
|27 d|19,440|15,746|0.534, 0.530, 0.528|2.04|75.8|
|54 d|38,880|62,983|1.022, 1.024, 1.023|15.73|76.1|
|81 d|58,320|141,714|1.518, 1.638, 1.523|52.69|78.9|

Projection = median call seconds × full grid length / 4,096. For eight two-sector hosts with ten trials each, A alone would use about 26 minutes of serial kernel time. Nulls, vetting, preprocessing, weighted fits, I/O and pre-existing worker load are excluded. This is a sizing scenario. It authorizes no downloads. Budget raw storage from the actual product manifest before queueing. Four double arrays for one 54-day window alone take 4 × 8 × 38,880 bytes, about 1.19 MiB, excluding FITS, masks, periodograms, backups and working copies.

The [Astropy BLS grid definition](https://docs.astropy.org/en/stable/api/astropy.timeseries.BoxLeastSquares.html) (8.0.3, accessed 2026-12-19) uses frequency step = frequency factor × shortest duration / span². At the same bounds and phase resolution, a 1,000-day baseline would therefore require approximately 21.6 million periods even with large gaps. Use a bounded segmented or event-based search for widely separated visits, then measure its alias losses. Reproduce the timing sample from the locked environment on macOS with the following code.

```sh
OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 .venv/bin/python - <<'PY'
import resource
import time
import numpy as np
from astropy.timeseries import BoxLeastSquares

for sectors in (1, 2, 3):
    t = np.arange(27 * 720 * sectors) / 720
    b = BoxLeastSquares(t, np.random.default_rng(123).normal(size=len(t)))
    d = np.array([1, 2, 3, 4]) / 24
    p = b.autoperiod(d, minimum_period=1, maximum_period=10)
    test = p[np.linspace(0, len(p) - 1, 4096).astype(int)]
    times = []
    for _trial in range(3):
        start = time.perf_counter()
        _ = b.power(test, d, method="fast", oversample=5)
        times.append(time.perf_counter() - start)
    print(len(t), len(p), times, np.median(times) * len(p) / len(test),
          resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20)
PY
```

## Review required before any launch

1. Resolve source, access and survey-overlap gaps. Freeze a small, versioned population, query cutoff, inclusion log, external catalog snapshots, follow-up workflow and storage estimate. Document what remains missing.
2. Demonstrate positive and false-positive controls, injection completeness, matched false-alarm performance and parameter accuracy across the proposed regime. Require a defensible follow-up burden and explicit scientific reason to proceed.
3. Pass the operational acceptance tests including interruption, restore and extended unattended evaluation. Define resource caps and stop conditions.
4. Present updated evidence, failures, uncertainties and a specific campaign configuration to the owner for explicit approval of **both** feasibility and campaign. Neither a positive control nor a benchmarking result grants permission for discovery. External contact, publication and large downloads remain separate decisions.

## Development evidence added 2026-12-19 UTC

The [paired control experiment](../docs/mask_comparison.md) is exploratory.
It uses a phase template on one previously inspected host, with only five
injections. Two changes to the recovery outcome arose from window coverage.
This cannot settle hypothesis B. The [physical fits](../docs/fits.md)
give a starting point for another subtraction test. The [catalog conflict](../docs/catalogs.md)
and [pixel control](../docs/pixels.md) require explicit tests of mistaken
vetoes and unresolved blends. None of the three prospective hypotheses
has been adjudicated. The recommendation remains bounded validation.
