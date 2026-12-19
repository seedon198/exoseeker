# Detrending sensitivity on the TESS controls

**2026-12-19 UTC.** In ten additional BLS searches, both alternatives found
the same planet periods as the original pipeline and retained both
catalogued EB exclusions. Fitted depth depended on detrending. The local
quadratic gave 7–8% shallower planet boxes relative to the original median
filter. No operational defaults or decision thresholds changed.

## Reproduction and scope

After the [standard control run](installation.md), use the installed root
environment, without any TLS dependencies.

```sh
.venv/bin/python experiments/detrending.py
```

Use `--objects PATH` to select the objects folder of another validation
store. The [script](../experiments/detrending.py) reads the five pinned
FITS products, checks their SHA-256 and FITS identity, and runs offline.
It never adds a worker job, research target or candidate. Each JSON result
in `results/detrending/` records the input filenames, checksums, versions,
source and lock hashes, filter and search settings, reference, signal, elapsed
time and UTC timestamp. The filename combines recipe and content digests.
A repeat checks the saved bytes and skips completed recipes. Keep these
files independently of Git. Comparison uses the original [development
ledger](implementation_status.md) as the baseline.

## Methods

The experiment follows the distinction between local filters and window
choice discussed in [Hippke et al. 2019](https://doi.org/10.3847/1538-3881/ab3984).
For background on nonuniform sampling and polynomial smoothing see
[Gorry 1991](https://doi.org/10.1021/ac00005a031). Sources accessed
2026-12-19. The code here implements the two stated operations directly.

All arms use the same good PDCSAP cadences and positive errors, the same
0.2-day gap boundaries, independent trends for each sector, and the same
[weighted BLS, diagnostics and development comparison](scientific_methods.md).
Only the trend calculation changes. The original uses a 0.75 d nominal
sample median. Two longer-window alternatives were specified before fitting.

* **Sample median, 1.25 d.** Reuse the original median implementation over
  an odd number of samples computed from nominal cadence. This isolates
  the window-length change. Sparse samples can stretch the effective span.
* **Local quadratic, 1.25 d.** At each cadence t, include actual times
  within ±0.625 d on the same segment. Fit flux to 1, u, u² by unweighted
  least squares, where u is the time relative to t divided by 0.625 d.
  Use the intercept at u = 0 as the local trend. Use only retained samples
  at edges. Reject singular fits and nonpositive or nonfinite trends.
  Some quality-filtered sequences here have as few as one point between
  cadence gaps. Evaluating the design matrix at actual times avoids
  the uniform-spacing assumption of a fixed convolution stencil. This
  changes both the estimator and the treatment of gaps and edges.

Flux and reported errors are divided by the estimated trend, ignoring
its uncertainty. Neither alternative masks events when estimating
the trend. A polynomial can absorb part of a transit. A median can shift
under large duty cycles. The nominal 1.25 d width is an exploratory
perturbation, with no claim that it is optimal.

## Measurements

Depth is the fitted BLS box in percent. Relative change in the final
column is 100 × (quadratic depth / original depth − 1).

| Control | Sectors | Original median (%) | Longer median (%) | Quadratic (%) | Relative change |
| --- | --- | ---: | ---: | ---: | ---: |
| WASP-18 b | 2 | 1.0074 | 1.0082 | 0.9365 | −7.04% |
| WASP-18 b | 2 + 3 | 1.0059 | 1.0058 | 0.9351 | −7.03% |
| WASP-4 b | 2 | 2.4209 | 2.4301 | 2.2259 | −8.05% |
| TIC 9054370 | 2 | 2.9441 | 3.0036 | 2.7350 | −7.10% |
| TIC 8989778 | 2 | 14.5654 | 16.2114 | 17.9607 | +23.31% |

Only the TIC 9054370 quadratic fit moved the period grid maximum,
from 1.59494315 to 1.59501375 d (+6.10 s). The result remained a
half-period EB alias with odd/even mismatch. TIC 8989778 still triggered
deep-eclipse and strong half-phase flags. Neither planet acquired a
diagnostic flag. The planet box widths were unchanged at 1.9 h and 1.8 h
for WASP-18 and WASP-4 respectively. Period agreement on a discrete grid
does not imply exact timing agreement or validate the physical depth.

## Checks and limitations

The ten searches took 58.87 s in aggregate in this run on the M2. Timing
includes any uncached detrending per case, with processed sectors reused in
memory. The second invocation verified and skipped all ten results.
Independent checks recomputed both filename hashes for every output and
compared the measurements against the stored BLS results. An isolated
in-memory check recovered a quadratic on two irregularly sampled segments
separated by a discontinuity to absolute tolerance 10⁻¹². A two-point
segment correctly raised an error.

These are dependent observations of four selected hosts. The ratios
measure sensitivity to the filter, not absolute distortion against known
ground truth. Preserve these development outcomes. Compare transit
injections before each filter on independent hosts, calibrate false triggers,
and check gaps and stellar variability separately before ranking methods.
