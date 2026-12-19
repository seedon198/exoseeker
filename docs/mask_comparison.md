# Mask or subtract a known periodic signal?

**Post hoc development experiment, 2026-12-19 UTC.** The same five synthetic
companions were injected into real SPOC photometry of WASP-18. Joint BLS met
the original recovery rule in **one of five** masked trials and **four of
five** template-subtraction trials. The individual-sector union had the same
outcomes. Two changes reflect a difference in observable events even though
both methods found accurate periods. The experiment neither estimates
population completeness nor establishes a superior pipeline.

## Reproduction and isolation

Use the locked [project environment](installation.md) and existing,
checksum-pinned TESS sectors 2 and 3 for TIC 100100827. If missing, obtain
the development controls with the documented validation command. No worker,
live database, external service or network is used by the experiment.

```sh
export OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1
.venv/bin/python experiments/mask_comparison.py --objects data/objects
EXOSEEKER_TEST_DATA=data .venv/bin/python -m pytest -q tests/test_masks.py
```

The script writes one development-only JSON under
`results/mask-comparison/`. The filename is its SHA-256. The report records
input products, hashes, scientific settings, Python and library versions,
code and lock digests, seed, truth, per-arm peaks with timing offsets,
integer event counts, aliases, confounds, retention and elapsed time. Copy
the JSON and matching code revision separately from any operational backup.

To reuse an original [masked trial file](../experiments/README.md), append
`--masked results/injections/FILENAME.json` with an actual matching path.
The cache requires the canonical digest of the original trials and
uninjected peaks, matching experiment configuration, scientific code,
package versions, RNG draws and inputs. The sole lock exception is the
verified one-line project version change from 0.1.0 to 0.2.0 with identical
remaining bytes. Both hashes are recorded. Omit the option to recompute
both methods.

## Fixed comparison

The original failure analysis motivated this experiment. The method and
coverage cuts were fixed before executing the subtraction arm. The controls
are reused, with no independent test set. The model is an empirical estimate
of all flux repeating at the known orbital period. It is **not** the physical
transit model or independent sample specified in
[hypothesis B](../research/feasibility_report.md).

* The [manifest](../src/exoseeker/controls.json) and [original protocol](../experiments/README.md)
  identify the public [MAST data](https://archive.stsci.edu/missions-and-data/tess)
  and [Cortés-Zuleta et al. 2020 ephemeris](https://ui.adsabs.harvard.edu/abs/2020A&A...636A..98C/abstract),
  retrieved on 2026-12-19. The fixed period is 0.94145223 d. The mask
  discards samples within ±0.75 published durations of the predicted
  center or half-phase center. It retains 22,023 of 31,154 quality-selected
  samples.
* Reuse the [original script](../experiments/injection_recovery.py), seed
  20261219, five radius ratios, orbit parameters and seven-subsample
  [BATMAN](https://doi.org/10.1086/683602) model. Both arms multiply PDCSAP
  flux and errors by the transit model before detrending. Masking uses only
  ephemeris and times, so applying the mask before model evaluation retains
  identical model factors at every shared timestamp. The real-data test
  checks exact equality in both sectors and all five trials.
* Independently divide by the same sector-wise nominal 0.75 d median trend.
  Masking changes the time span represented by a fixed number of surviving
  samples. For subtraction, keep all quality-selected times. For each time
  t, query normalized flux at t + kP for each nonzero integer k in the same
  sector. Accept an exact sample or linear interpolation across at most
  1.5 nominal cadences, with no extrapolation. These values estimate the
  template only. Never insert a synthetic timestamp into the searched curve.
  Require five or more supporting orbits per sample. Use the median of the
  other orbits and subtract its deviation from unity. Sector 2 had 22–27
  supporting orbits per sample and sector 3 had 15–19.
* Recompute the trend and template independently after each injection. No
  synthetic ephemeris enters either estimator. Fit the same weighted BLS
  grid on each sector and their joint series, domain 1–8 d with 1–5 h
  coarse widths. The weights ignore uncertainty in trend and template.
  Apply the original scoring function unmodified. Require period within
  0.2%, three observable transits, and first and last predicted times
  within half an injected duration under one cycle count. Observable means
  at least half the duration sampled in the box, with a point on each side
  between one-half and one duration from center. A matching uninjected
  peak would count as confounded and a miss. No such match or half/double
  period alias occurred in these trials.

## Joint results

Overlap counts full-data observable midpoints falling inside the known
mask. Coverage counts observable windows independently for each method.
The final column reports whether the leading peak passed every check.

| Radius ratio | True P (d) | Overlap | Windows, mask / subtract | Leading P, mask / subtract (d) | Recovery, mask / subtract |
| ---: | ---: | ---: | ---: | ---: | --- |
| 0.010 | 2.68123 | 4 | 8 / 17 | 1.88375 / 6.42184 | No / No |
| 0.015 | 2.33803 | 5 | 9 / 18 | 1.88526 / 2.33790 | No / Yes |
| 0.025 | 3.58077 | 3 | 5 / 13 | 3.58088 / 3.58061 | Yes / Yes |
| 0.040 | 7.42931 | 1 | 2 / 6 | 7.42940 / 7.42934 | No / Yes |
| 0.065 | 6.59242 | 0 | 0 / 8 | 6.59253 / 6.59232 | No / Yes |

Only one of the three trials with adequate event counts in both arms
changed from a wrong period to a recovery. The two deepest injections
already had accurate masked periods. At ratio 0.065, masks removed required
shoulder samples even though none of the injected centers overlapped a
mask. The two highest ratios fall outside the proposed hypothesis B range.

### Adverse effects

Depth retention divides the mean fractional dimming between injected and
uninjected processed flux by the mean injected dimming over the same
in-transit samples. The common column restricts the subtraction result to
mask-surviving timestamps. It does not refit the template on that subset.

| Radius ratio | Samples, mask / all | Mask | Subtraction, common | Subtraction, all |
| ---: | ---: | ---: | ---: | ---: |
| 0.010 | 1,098 / 1,445 | 84.8% | 85.9% | 87.3% |
| 0.015 | 1,087 / 1,579 | 85.8% | 79.4% | 80.5% |
| 0.025 | 614 / 933 | 88.2% | 87.1% | 90.1% |
| 0.040 | 453 / 669 | 91.4% | 86.9% | 87.3% |
| 0.065 | 749 / 881 | 96.4% | 91.0% | 90.4% |

On common samples four of five injections lost more fractional depth with
subtraction. Repeated phases can self-subtract. A [unit test](../tests/test_masks.py)
demonstrates total removal of a perfectly synchronous dip. Median
detrending, missing data and template estimation are coupled here.

The strongest uninjected joint peak moved from 1.88375 d with formal depth
SNR 18.54 to 1.32214 d with SNR 9.90. These are unvetted maxima from a
grid search. Neither is evidence of a new companion. There is no calibrated
alarm threshold, trial correction or template covariance model. Next compare
methods on distinct hosts with matched false-alarm budgets, prespecified
overlap strata and explicit tests of orbital commensurabilities.

## Execution record

Local M2, macOS 26.7.2, Python 3.12.13, NumPy 2.5.5, SciPy 1.18.1,
Astropy 8.0.3 and batman-package 2.5.3 on 2026-12-19 UTC. A full paired
rerun with project lock 0.2.0 took 43.92 s including 17.88 s for the original
masked workflow and 26.00 s for the template workflow. The latter includes
estimating the recurring signal and searching more data. These are elapsed
times under local load. The full report SHA-256 was
`e842a1c81639a610faf41e738fefe4c612b133eb007d609f02e95337110e9f36`.

The initial cached comparison took 26.07 s. A first uncached replay aborted
because metadata tuples were compared directly to serialized lists. The
script now compares equivalent JSON structures. An uncached rerun and a
second cached comparison (26.01 s) reproduced the initial results. The
canonical paired SHA-256 was identical in all three completed reports,
`fff9fbf4bb028885aa05b6cf646edcdeea43e4d294a1d59dd41c64ee1ea6fa83`,
using `hashlib.sha256(json.dumps(report["paired"], sort_keys=True).encode()).hexdigest()`.
This tests local reproducibility only. Six tests passed with the real files
enabled, including exact equality of injected factors on every shared
sample. Ruff checks and report digest verification passed.
