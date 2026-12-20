# Conditional trigger calibration on two development hosts

**Protocol fixed 2026-12-19 UTC before execution.** Explore a common
target trigger budget after the [earlier experiment](paired_trials.md)
found unequal trigger counts. All underlying observations already informed
development. No new observations, pilot hosts, prospective science validation,
publishable detection thresholds or candidate decisions enter this run.
Synthetic and transformed records live under a separate experiment path.
The worker mirrors verified progress into dedicated calibration tables in
the same database as the operational queue. They never become detections,
signal groups or reviews. See [checkpoint storage](calibration_store.md).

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

## Execution and integrity contract

The protocol commit is `81135cc` and the runner commit is `c96132a`.
Use the project's locked Python environment. If the worker is supervising
this experiment, use the worker controls. Do not launch a second runner.
The following standalone rehearsal uses a different results directory
and limits each invocation to one new case. It needs local control files
and makes no network requests.

```sh
PYTHONPATH=src .venv/bin/python -m experiments.calibration.run \
  --objects data/objects --output results/calibration-rehearsal --steps 1
.venv/bin/python -m pytest -q tests/test_calibration_run.py
```

A repeated command verifies the stored prefix before resuming. The default
output is `results/calibration`. Omitting `--steps` permits up to 4,638 new
pairs, bounded by the remaining fixed cases. The process exits when the
plan is complete. A lock serializes writers. SIGTERM or SIGINT after startup
requests a stop after the current pair, as does an existing file named
`PAUSE` in the output directory. Resource or lock contention returns 75.
Preserve intact snapshots before changing environments. A source, platform,
Python or scientific package change can prevent safe resume. The recipe
pins the dependency lock apart from the project distribution's own version
line. Each pair also records the exact lock digest used at that time.

* The recipe ID is the SHA-256 of `<recipe>/recipe.json`. It captures
  the design, data, preprocessing, measurement code and environment.
* Trials in `<recipe>/trials/` use consecutive zero-based four-digit indices
  and full-file SHA-256 suffixes. Metadata uses a `sha256` field over
  sorted compact JSON excluding that field. Hashes detect accidental
  changes. Only consume locally trusted records.
* Atomic `summary.json` includes the current counters and a prefix digest
  over the ordered concatenated binary trial digests. The UTC update time
  is the most recent completion. A crash after an immutable trial is
  persisted can leave the summary behind. Verified later trials are reused.
  A gap or damaged checkpoint requires a trusted restore. The active
  pair may repeat, along with reconstruction of its in-memory preprocessing.
* At 1,998 pairs `<recipe>/freeze.json` records per-host thresholds and
  calibration prefix. At 3,998 pairs the next stage prepares the fixed
  uninjected comparison in `<recipe>/baseline.json` before any injections.
  Evaluation and injection checkpoints bind to these dependencies. At
  4,638 pairs `<recipe>/final.json` holds measured control crossings and
  intervals per host, conditional recovery maps, and subset counts.
  Until that point the summary reflects a partial run only.

## Initial execution record

Two separate `--steps 1` runs on 2026-12-19 UTC produced the first two
paired calibration checkpoints, one for each development host, under recipe
`4a9474f16fe9e2ed99cd15b7d27b76735c0689d07b2bc562c4870d58485c6acf`.
The second invocation resumed at index 1. Offline verification matched
the recorded summary and both input file identities. RSS samples at the
first two boundaries were below 167 MiB. Ten tests passed, including a
reduced fixture run across all three stages, late summary recovery,
corruption, incompatible paths, boundary pause and writer exclusion.
Those fixture results do not describe any real scientific performance.
The full calibration, evaluation and injection outcomes are pending in
this initial record. Consult the persisted summary for current progress.

## Completed run · 2026-12-19 20:46:01 UTC

All 4,638 paired checkpoints verified under the recipe above. The 1,998
calibration draws set the thresholds. The following 2,000 independent
sign-control draws and 640 fresh synthetic transits produced these results.

| Development host | Mask triggers, 95% interval | Subtraction triggers, 95% interval | Mask recoveries | Subtraction recoveries |
| --- | --- | --- | --- | --- |
| WASP-18 | 42/1,000 (3.04–5.64%) | 69/1,000 (5.41–8.65%) | 130/320 | 170/320 |
| WASP-4 | 43/1,000 (3.13–5.75%) | 59/1,000 (4.52–7.55%) | 66/320 | 92/320 |

The observed control trigger counts differ on both hosts. Both paired
trigger difference intervals include zero. Over the full injection grid,
masking recovered 196/640 (30.6%) and template subtraction 262/640
(40.9%). The paired difference was +10.31 percentage points with a
prespecified conditional 95% bound of −0.42 to +21.05 points. Among the
542 trials with at least three observable events for both methods, the
counts were 196 and 226. The differing windows and trigger counts and
the reuse of just two stars prevent a claim of better sensitivity at a
matched trigger rate. Retain the original thresholds and both outcomes.

The [final JSON](http://127.0.0.1:8766/studies/calibration/4a9474f16fe9e2ed99cd15b7d27b76735c0689d07b2bc562c4870d58485c6acf/final.json)
contains the eight recovery cells, per-host intervals, aliases and
conditional counts. Its file SHA-256 is
`6801df08a1007b392516ea6137d2edb5e9ed3b8340069116786115b091af8c20`.
The file, dashboard export and report from the restored automatic snapshot
were byte-identical. These are development measurements only.

## Post hoc audit of paired sign triggers · 2026-12-20 UTC

The original scheduled experiment measured each trigger rate. A separate
[read-only audit](../scripts/paired_triggers.py) now reconstructs which sign
draws triggered either or both methods. It reads a trusted completed
snapshot, verifies the calibration prefix and pinned final result above,
and checks each stored decision against the frozen cutoff, formal SNR and
three-box eligibility. No cutoff or original result changes. Run from the
matching checkout with the snapshot directory containing `state.sqlite`.

```sh
.venv/bin/python -m scripts.paired_triggers /absolute/path/to/SNAPSHOT
```

| Fixed development host | Neither | Mask only | Subtract only | Both | Subtract minus mask, percentage points | Simultaneous interval, points |
|---|---:|---:|---:|---:|---:|---:|
| WASP-18 | 895 | 36 | 63 | 6 | +2.70 | +0.10 to +6.33 |
| WASP-4 | 908 | 33 | 49 | 10 | +1.60 | −0.98 to +4.89 |

These counts came from the 00:52:01 UTC snapshot. The observed imbalance
on WASP-18 is compatible with both a small positive difference and
differences above the proposed margin. The [planning criterion](../research/feasibility_report.md#decision-criteria)
requires a whole interval inside ±0.5 percentage points. **Neither
comparison establishes equivalence.** These transformed sign controls
do not measure real survey false alarms. The predeclared bounds in the
original analysis remain the primary record.

For each fixed host assume independent, identically distributed paired
draws conditional on the input series and frozen thresholds. Let q be
the chance that the arms disagree and p the chance that subtraction
alone triggers given a disagreement. The difference in trigger
probabilities equals q(2p − 1). The number of disagreements among 1,000
draws has a binomial distribution with parameter q. Given that count,
the subtraction-only count is binomial with parameter p. Use the full
[0,1] range for p with no disagreements. Bound each parameter with a
central 98.75% [Clopper–Pearson interval](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats._result_classes.BinomTestResult.proportion_ci.html).
The probability of any of the four parameter intervals missing its
parameter is bounded by 4 × 1.25% under the model, using the
[Bonferroni inequality](https://www.itl.nist.gov/div898/handbook/prc/section4/prc473.htm).
Evaluate all four corners per host to bound the bilinear difference.
Both references accessed 2026-12-20 UTC. This simultaneous construction
was chosen after the original study and cannot undo selection effects.
A future confirmatory comparison needs new hosts and a frozen protocol.
