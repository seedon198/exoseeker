# Conditional transit fits on two known TESS controls

**2026-12-19 UTC, exploratory development analysis.** The fitted durations
are closer to the pinned transit durations than the BLS box widths on these
two controls. The planet-to-star radius ratios move substantially with the
assumed limb darkening. The intervals below describe variation among
sampled events under fixed assumptions. They exclude model uncertainty.

## Reproduce

Complete the [standard validation](installation.md) first. From the
repository root, with the locked application installed, run

```sh
PYTHONPATH=src .venv/bin/python experiments/physical_fit.py
PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_fit.py
.venv/bin/exoseeker attach-fit results/fits/*.json
```

The [experiment](../experiments/physical_fit.py) only reads the existing
BLS store and the pinned FITS files. The final command attaches these
measurements to the exact persisted BLS runs. The two JSON outputs
under `results/fits/` record the source products, run and checkpoint
digests, code and dependency hashes, parameters, bootstrap draws and
a diagnostic plot series. Subsequent invocations verify the content
checksum and case metadata before reuse. Use a fresh `--output PATH`
to preserve old fits across revisions, and `--root PATH` to select a
different control store. The science worker and default BLS rules are
unchanged. On Python 3.12 the setuptools import must precede BATMAN
for its distutils dependency.

## Model and selection

1. Require the matched control manifest, checksum-verified products, FITS
   identity and completed [BLS run](scientific_methods.md). Use the original
   quality-filtered PDCSAP flux in the combined checkpoint. Restore its
   uncertainty by multiplying the normalized error by its stored trend.
   The BLS period and epoch define cycles, with epoch shifted by whole
   periods near the middle of the data. The catalog ephemeris is for
   comparison only.
2. If D is the full BLS width, take windows ±2D from the predicted
   midpoints. Require at least 12 samples inside ±0.5D and 12 on each
   side in the two shoulders between 0.9D and 2D from center. Fit a
   per-event line to the shoulders with inverse-variance weighting.
   Divide flux and uncertainty by the line. No interpolation into gaps.
3. Fit a circular, dark companion model via
   [BATMAN](https://doi.org/10.1086/683602) (Kreidberg 2015,
   [tutorial](https://lkreidberg.github.io/batman/docs/html/tutorial.html)),
   distribution version 2.5.3. Set quadratic limb darkening to [0.3, 0.2]
   as an illustrative fixed template. Approximate the nominal 120 s
   cadence as rectangular, averaging seven evenly spaced subinterval
   midpoints. BATMAN includes endpoints, so its sample span is 6/7 of
   the cadence. This omits subexposure gaps and rejected frames.
4. Minimize squared residuals divided by the reported variances on the
   unbinned data using bounded SciPy least squares. Fit the center epoch
   offset within ±0.02 d, period within ±0.001 d of BLS, radius ratio
   k from 0.02 to 0.3, scaled semimajor axis A from 2 to 15, and squared
   impact parameter b² from 0 to 1. The domain does not span all grazing
   geometries. Report the integrated mid-transit depth. The circular
   first-to-fourth contact duration is P/π × arcsin(√(((1+k)²−b²)/(A²−b²))),
   following [Winn 2010, Eq. 14](https://arxiv.org/abs/1001.2010).
5. Use a [pairs cluster bootstrap](https://faculty.econ.ucdavis.edu/faculty/cameron/e240f/slidesJHR_cameron_august2015.pdf#page=25)
   (Cameron 2015) with each event as one cluster. Initialize the NumPy
   generator with 20261219 per host. Draw as many events as retained,
   with replacement. Refit from the full solution, multiplying normalized
   residuals by the square root of the event multiplicity. Retain converged
   fits with at least three distinct events. Each of the 256 draws per
   host passed. The percentile spread is conditional on the selected
   windows, local baselines and adopted physical model. Correlations
   across events, stellar variability, dilution, transit timing changes,
   eccentricity, limb-darkening uncertainty and host-parameter uncertainty
   are outside this calculation. All sources accessed 2026-12-19.

## Actual fits

Each bracket shows the 16th and 84th event-bootstrap percentiles.
Epochs are near the center of the local observations, not the earlier
reference epochs. Both hosts were selected for a known deep signal.

| Measurement | WASP-18 b, sectors 2 + 3 | WASP-4 b, sector 2 |
| --- | ---: | ---: |
| Retained events / cadences | 46 / 10,304 | 18 / 3,810 |
| Period (d) | 0.94145243 [0.94145100, 0.94145411] | 1.33823307 [1.33822192, 1.33824380] |
| Epoch (BJD TDB) | 2458379.877113 [2458379.877094, 2458379.877138] | 2458367.228589 [2458367.228516, 2458367.228649] |
| Duration (h) | 2.1914 [2.1889, 2.1945] | 2.1690 [2.1596, 2.1769] |
| Mid-transit depth (%) | 1.0905 [1.0887, 1.0927] | 2.7001 [2.6873, 2.7118] |
| Radius ratio | 0.09826 [0.09816, 0.09841] | 0.15405 [0.15343, 0.15452] |
| Scaled semimajor axis | 3.485 [3.466, 3.501] | 5.332 [5.270, 5.405] |
| Impact parameter | 0.352 [0.339, 0.366] | 0.273 [0.215, 0.311] |
| Unbinned residual RMS (ppm) | 542 | 2,652 |
| Fit and resampling time (s) | 14.67 | 7.70 |

Two of the 48 WASP-18 BLS windows did not pass the stricter coverage
rule. One WASP-4 bootstrap fit approached the central-transit boundary
(b² < 10⁻⁵). The fitted periods differ from the [pinned references](../src/exoseeker/controls.json)
by +0.018 and +0.104 seconds respectively. Such agreement on known
controls gives no independent validation. Catalog depth definitions can
differ from a modeled central depth. No absolute radius is inferred.

The plot groups the same flux and model samples into two-minute phase
bins after fitting. Inverse-variance weighted hours relative to the
nearest fitted center, normalized flux and model use identical weights.
Residuals are flux minus model in ppm. Empty bins are omitted.

## Sensitivity and verification

In a post hoc check, changing just the first quadratic limb-darkening
coefficient to 0.2 and 0.4 produced radius ratios 0.09964 and 0.09634
for WASP-18 and 0.15675 and 0.15095 for WASP-4. The latter high-coefficient
fit approached a central transit. These shifts exceed the percentile spreads.
They are illustrative sensitivity checks with no probability assigned to
the coefficient values. The principal outputs retain their original settings.

```sh
PYTHONPATH=src .venv/bin/python - <<'PY'
from experiments import physical_fit as f
f.CONFIG["draws"] = 1  # Only read point estimates from this diagnostic
for tic in f.CASES:
    case, curve, bls = f.load(f.ROOT / "data", tic)
    for u1 in (0.2, 0.4):
        f.CONFIG["limb_darkening"] = [u1, 0.2]
        print(tic, u1, f.fit(case, curve, bls)["signal"])
PY
```

Four offline tests passed, covering exposure quadrature and geometry,
window selection, baseline normalization, plot alignment and bad cached
reports. Both stored records passed reuse checks. An in-memory WASP-4
replay reproduced the signal, all bootstrap draws, plot and provenance
exactly on this machine. Before any scientific use, test dilution, limb
darkening, eccentricity, correlated noise across events, per-event timing
and competing binary models on independently selected controls.
