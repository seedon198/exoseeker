# Conditional trigger calibration on two development hosts

**Protocol fixed 2026-12-19 UTC before execution.** Explore a common
target trigger budget after the [earlier experiment](paired_trials.md)
found unequal trigger counts. All underlying observations already informed
development. No new observations, pilot hosts, prospective science validation,
publishable detection thresholds or candidate decisions enter this run.
All synthetic and transformed records stay outside the live science store.

## Design

[Fixed constants](../experiments/calibration/design.json) reuse the
[original pin and grid manifest](../config/paired_trials.json), including
only WASP-18 TESS sectors 2+3 and WASP-4 sector 2. Search, time conventions,
stellar parameters, quality flags, event support, transformations, and
injection models follow [the paired protocol](paired_trials.md). The
fixed white-noise SNR threshold of 10 is replaced by a per-host, per-arm
rank statistic. Each trial uses one realization paired across the masking
and phase-subtraction arms. Keep only the strongest weighted BLS peak in
each arm. A peak with fewer than three observable fitted boxes is assigned
score −∞. Otherwise use its formal white-noise depth SNR. The peak search
does not use the injected period or other injection truth.

* Use independent NumPy PCG64 streams keyed by seed 2026121947, TIC,
  phase (0 calibration, 1 evaluation, 2 injection) and within-phase index.
  Draw block signs independently by sector and 0.75 d time bin, applying
  the same signs on shared samples. Preserve the nominal cadence and
  observed timestamps. Neither original nor inverted residuals enter
  fitting. The earlier stress test reports those cases separately.
* For each host and arm, use the 50th highest score among 999 random
  block-sign trials as threshold. Fail closed for fewer than 50 eligible
  scores. Freeze all four thresholds as one immutable object referencing
  the exact calibration checkpoints before evaluating any other case.
  Compare with strict >. There is no post-evaluation retuning.
* For one **new** sign vector and 999 calibration vectors assumed
  identically and independently distributed conditional on the same
  series, a random tie-breaking rank among the 1,000 scores is uniform.
  Exceeding the threshold strictly places the new vector among the
  largest 50 even after breaking ties. Thus the marginal crossing
  probability is at most 5% over calibration and new draws. See the
  exchangeable rank approach of [Angelopoulos and Bates, 2021-07-15](https://arxiv.org/abs/2107.07511).
  A particular frozen threshold need not yield exactly 5%. This concerns
  random sign vectors only. It confers no distributional guarantee
  about real observations. Sign changes may suppress coherent signals,
  preserve others and introduce discontinuities.
* Score 1,000 fresh sign vectors per host. Report crossings and 95%
  [Clopper–Pearson intervals](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats._result_classes.BinomTestResult.proportion_ci.html)
  conditional on the frozen thresholds, transformations and light curves.
  No pooling of the two hosts for interval estimation of individual
  crossing probabilities. Also report paired difference bounds. Compare
  counts directly before interpreting recovery. Observed unequal rates
  invalidate a claim of equal realized trigger load.
* Generate 40 fresh injections per host × period bin × radius ratio,
  640 total. Use the [paired physics and window protocol](paired_trials.md).
  Score on actual, untransformed light curves after injecting, with the
  same frozen thresholds. Recompute uninjected peak controls to exclude
  pre-existing ephemeris matches. Record coverage and retained depth,
  counts on all cases, the common observable subset, overlap with known
  masks and misses including aliases. All planned injections stay in the
  denominator. No calibration or evaluation uses these synthetic signals.
* At completion give marginal 95% Monte Carlo bounds conditional on the
  calibration, fixed hosts and injection distributions, following the
  [previous Hoeffding construction](paired_trials.md). Stratify by host
  and by injection grid. Use paired differences in [−1,1] and separately
  bounded binary outcomes in [0,1]. Give conditional subsets as counts
  only. No population inference, simultaneous coverage, false-positive
  estimate or scientific ranking follows. Independent host-level
  calibration and untouched real evaluation targets remain necessary.

## Budget and persistence

One CPU thread, 4,638 pairs, no network, 128 MiB output allowance,
1 GiB free space reserve, host memory threshold 95% and process RSS
threshold 512 MiB, checked at pair boundaries. Extrapolating the previous
180.19 s over 100 pairs gives about 2.3 active compute hours. Actual
runtime includes any throttling, hashing, sleep and I/O. Persist each pair
as a content-verified immutable checkpoint. Serialize writers with an OS
lock and check at restart. PAUSE or a termination request stops new claims.
No login agent, discovery schedule or new target is authorized by this
protocol. Sources linked above were consulted 2026-12-19 UTC.
