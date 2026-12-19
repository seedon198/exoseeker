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
