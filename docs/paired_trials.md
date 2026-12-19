# Paired transit injections on two development hosts

**Fixed protocol, 2026-12-19 UTC. Synthetic tests on real photometry.**
This records the design before inspecting these draws. The two systems
were used in previous development. Neither system nor any transformation
may enter calibration or held-out evaluation. No candidate search, empirical
false-positive rate, or test of the prospective physical-model hypothesis
is authorized here.

## Fixed design

* Use only the three local [checksum pins](../config/paired_trials.json)
  selected from the [control manifest](../src/exoseeker/controls.json).
  [MAST TESS](https://archive.stsci.edu/missions-and-data/tess) two-minute
  SPOC PDCSAP, WASP-18 sectors 2+3 and WASP-4 sector 2, were retrieved
  2026-12-19. Keep the [existing ephemerides](scientific_methods.md)
  and quality policy. No new observations. The fixed time series differ
  in stellar properties, noise, and baseline. Do not attribute host
  differences to any single one of these.
* Use 80 injections. Within each host, draw five independent cases for
  each of four radius ratios 0.010, 0.015, 0.025, 0.040 and two log-uniform
  period ranges 2–4 and 4–8 d. Use independent PCG64 streams keyed by
  seed 2026121931, TIC, type and grid indices. Randomize phase and impact
  parameter uniformly, the latter over [0,0.8]. No redraws or censoring.
* Derive a/R from the first sector's FITS radius and log g as in the
  [original injections](../experiments/README.md). Use circular,
  seven-subsample [BATMAN](https://doi.org/10.1086/683602) transits
  with quadratic coefficients 0.3, 0.2, nominal cadence, and zero
  residual dilution. Apply the same relative model multiplicatively
  to original flux and errors before local detrending. This conditional
  test excludes upstream SPOC losses and stellar parameter uncertainty.
* Compare the [existing two procedures](mask_comparison.md) on each
  host's full baseline. Remove primary and half-phase windows extending
  ±0.75 published durations before the 0.75 d median filter, or subtract
  a leave-one-orbit-out phase template after that filter. Fit both
  independently on each injection. No synthetic ephemeris enters either
  preprocessor or BLS. The change includes effects of different filter
  support, template error, and different observed windows.
* Use the strongest weighted [BLS](../src/exoseeker/science.py) peak,
  1–10 d, 2, 3, 4 h coarse durations, frequency factor 2, phase oversampling
  5 and standard 81-period local refinement from 1 to 5 h. The restricted
  coarse grid trades sensitivity to short signals for runtime. Trigger
  if formal white-noise depth SNR ≥10 and at least three **fitted** boxes
  are observable. This engineering threshold has no calibrated significance.
* An observable event requires nominal in-box time covering at least half
  the duration and a sample on both sides between half and one duration
  from center. Recovery requires a trigger, period within 0.2%,
  ≥3 observable **injected** events on the arm's window, first and last
  such events within half a true duration using consistent cycle counts,
  and no equivalent timing match to the uninjected maximum. Record half
  and double aliases as misses. Keep every draw in the main denominator.
  Also show results conditional on ≥3 observable injected events on both
  windows, on the original quality-selected window alone, and by overlap
  of an original observable center with the known mask. Quantify mean
  depth retention on common timestamps by the [paired definition](mask_comparison.md).
* Include ten no-injection comparisons per host. For each arm search its
  original residuals, then residuals inverted about unity, then eight
  independent sign perturbations in contiguous 0.75 d bins anchored at
  each sector's TSTART. Preserve timestamps and errors, and use the
  same block signs for corresponding samples of each pair. These stress
  diagnostics can retain astrophysical signals and distort noise. Count
  threshold crossings separately. See [the selection protocol](../research/target_selection_strategy.md)
  for inversion context. Neither a trigger nor its absence establishes
  a signal's class. Matched false-alarm calibration requires separate
  hosts and substantially more evidence.
* Report recovery counts by host, period and radius ratio. At completion
  give marginal 95% Monte Carlo bounds for each fixed-grid cell, group
  and pooled fraction via [Hoeffding 1963](https://doi.org/10.1080/01621459.1963.10500830).
  Use half-width sqrt(log(40)/(2n)) for binary recovery and twice that
  for paired differences in [−1,1], clipped to the possible range.
  Independent draws are conditional on fixed host light curves. No
  simultaneous coverage, population, method-superiority or post-selection
  inference. Conditional subsets and transformed controls get counts only.
  References consulted 2026-12-19 UTC.
* Bound the run to one compute thread, 100 paired checkpoints, 32 MiB
  of outputs, a 1 GiB free-space reserve and 40 minutes per invocation
  checked between pairs. No network or writes to the live store. Fail
  closed on missing or changed inputs. Resume verified trial checkpoints.

## Reproduction and checkpoint handling

Use the [locked installation](installation.md) with verified development
products already present. The trial code and original lock are in commit
`3b94b0d`. The protocol and configuration were committed separately as
`ec5b20b` before the trials. For an exact replay use the matching revision
in an isolated checkout, passing the existing observation directory by
absolute path. Never rebuild the environment under active workers.

```sh
PYTHONPATH=src .venv/bin/python -m experiments.paired_trials --objects data/objects
PYTHONPATH=src .venv/bin/python -m experiments.paired.report
EXOSEEKER_TEST_DATA=data .venv/bin/python -m pytest -q tests/test_paired.py
```

The default output is `results/paired/`. Use `--output DIR` for another
experiment destination and `--folder DIR` for the report. For a bounded
rehearsal add `--steps 2` to compute just the next two missing cases. Run
again without that option to complete. Both commands work offline. The
CLI sets numerical thread limits before importing scientific libraries.
It checks for at least 1 GiB of free space and host memory usage below 95%
between cases. On resource exhaustion rerun when resources permit.
The separate validation worker never dispatches these synthetic trials.

The SHA-256 of the recipe, including package versions, source hashes and
input metadata, names the trial directory. Each immutable JSON checkpoint
contains one pair with its draw, score, UTC completion and compute cost.
The checkpoint filename is its complete SHA-256. A file lock excludes
another writer. The script checks identity and checksums on restart,
skips existing trials and atomically publishes a new `summary.json`.
A completed run also freezes a copy in the recipe directory with a
`.summary` suffix. Interrupted stages can repeat at most the active pair
plus rebuilding small in-memory preprocessing arrays. A damaged checkpoint
blocks reuse. Restore it from a verified copy or use a fresh output path.
Keep the entire experiment directory for recovery. The report checks
each checkpoint and recomputes summary statistics before writing the PNG
map and ZIP containing the map, CSV, JSON, script identity and checksums
inside `<recipe>/reports/`. Older recipes have distinct directories.
The digests protect against accidental changes. Use only trusted inputs.

## Results on the prespecified grid · 2026-12-19 UTC

**Masking recovered 22/80 and subtraction 34/80.** Conditional 95%
Monte Carlo bounds were 12.3–42.7% and 27.3–57.7%, respectively. The
paired difference was +15 percentage points, with conservative bounds
of −15.4 to +45.4 points. The threshold triggered more often on
the no-injection controls with subtraction. This comparison does not
establish a sensitivity gain at a fixed false-alarm rate.

| Injected period | Radius ratio | Mask | Subtraction |
| --- | ---: | ---: | ---: |
| 2–4 d | 0.010 | 0/10 | 0/10 |
| 2–4 d | 0.015 | 0/10 | 4/10 |
| 2–4 d | 0.025 | 4/10 | 5/10 |
| 2–4 d | 0.040 | 10/10 | 10/10 |
| 4–8 d | 0.010 | 0/10 | 0/10 |
| 4–8 d | 0.015 | 0/10 | 2/10 |
| 4–8 d | 0.025 | 4/10 | 5/10 |
| 4–8 d | 0.040 | 4/10 | 8/10 |

The sampled depths ranged from 100 to 1,846 ppm. Both methods recovered
22 injections, neither recovered 46, and only subtraction recovered the
other 12. Five of the latter 12 lacked three observable injected events
on the masked window. Of 76 draws meeting that condition on the original
window, 68 met it on both. Recovery on those 68 was 22 versus 29.
Of 61 draws with a center in a known mask, 19 versus 30 recovered.
Neither arm showed a half/double period alias or pre-existing timing match.
Median common-sample depth retention was 87.3% versus 85.1%. Subtraction
retained less depth on 60 of the 80 draws.

| Development host | Injection recovery, mask / subtraction | No-injection triggers, mask / subtraction |
| --- | --- | --- |
| WASP-18 | 15 / 26 of 40 | 6 / 10 of 10 |
| WASP-4 | 7 / 8 of 40 | 0 / 0 of 10 |

Across hosts there were 0 versus 1 trigger in the two original residual
searches, 1 versus 1 after inversion and 5 versus 8 after the 16 block
sign transformations. The apparent difference in recovery concentrates
on the host with many triggers. Absolute trigger rates from these derived
time series cannot be transferred to other targets. Each method fits
a different effective baseline. A more defensible next development test
would compare recovery under an equal **target** trigger budget using
independent calibration and evaluation transformations. Even that test
would describe just two fixed hosts and the chosen transformations.

### Execution evidence

On macOS arm64, Python 3.12.13, all 100 serialized pairs took 180.19 s
in aggregate, maximum 3.10 s per pair. The largest RSS sample at a
checkpoint was 133.38 MiB. This excludes possible intra-pair peaks.
The first invocation computed two controls. The second resumed with 98
new checkpoints. Repeating the command computed zero new cases.
Independent in-memory replays of zero-based cases 30 and 31 matched
the original scientific data digests exactly. The 200-row CSV and all
ZIP contents passed checksum checks. Both export passes returned identical
PNG and ZIP hashes. Local test execution passed eight tests with real data
enabled, seven with one intentional skip in offline fixture mode.
An initial plain pytest collection omitted the checkout from sys.path.
The test now uses a scoped import path and both invocations passed.

* Recipe SHA-256 `be3be1874229e010e7f7cc1b9739d42994f9e6957bdd1241df40feb72b5249fd`
* Ordered scientific records SHA-256 `2f58f006f9d0ef928d6099e561f73a6b667d5d52a6f416c433494aa10f061ca3`
* PNG SHA-256 `9b4cde93843cb829e784291ad01886190504356d5f4b88c8b005e3d867f35eb8`
* ZIP SHA-256 `81cac3346919f5faff9245c5a7e600d701a716f7a956a90fd7f11ef3d2b531ec`
