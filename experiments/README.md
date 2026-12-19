# Injection recovery on WASP-18

**Synthetic signals on real observations. Development only.** These results never enter the observatory database, human queue or discovery counts. The experiment makes no network calls. The preceding validation command obtains the public controls.

## Reproduction

From the repository root, after [installation](../docs/installation.md), run

```sh
.venv/bin/exoseeker validate
.venv/bin/exoseeker files
.venv/bin/python experiments/injection_recovery.py --objects data/objects
```

For an alternate worker root substitute its `objects` directory. To use copies already on disk, pass `--fits PATH_SECTOR_2 PATH_SECTOR_3` instead. The script checks both SHA-256 values against [the control manifest](../src/exoseeker/controls.json), then validates FITS integrity, host, sector, flux units and time metadata. A new file under ignored `results/injections/` holds the UTC time, configuration, input IDs and hashes, seed, package versions, code hashes, uninjected peak summaries, injected parameters and outcomes. Paths to these results are printed. Preserve the JSON and matching code revision for long-term audit.

## Design fixed before the run

* Source observations are [MAST TESS](https://archive.stsci.edu/missions-and-data/tess) SPOC two-minute PDCSAP, TIC 100100827, data release 42, sectors 2 and 3. Archive and reference data accessed 2026-12-19. The two FITS primary headers report TIC v8.1, radius 1.34658003 solar radii and log g 4.25879002 (cgs).
* Require zero quality flags, finite samples and positive errors. Mask within ±0.75 durations of each predicted primary and half-phase secondary before local detrending. Use [NASA Exoplanet Archive WASP-18 b](https://exoplanetarchive.ipac.caltech.edu/cgi-bin/DisplayOverview/nph-DisplayOverview?objname=WASP-18+b), the Cortés-Zuleta et al. 2020 solution pinned in the manifest, with 0.94145223 d, BJD TDB 2456740.8056 and 2.21 h. This approximate secondary mask assumes circular timing. Keep all remaining gaps.
* Use NumPy seed 20261219. Fix five radius ratios and draw one log-uniform 2–8 d period, uniform impact parameter in [0, 0.8] and uniform phase per ratio. Use a circular orbit and derive scaled semimajor axis from Kepler's law using GM = gR². Generate a [batman](https://doi.org/10.1086/683602) (Kreidberg, 2015-11, accessed 2026-12-19) model with illustrative quadratic limb darkening [0.3, 0.2] and seven sub-samples over the nominal cadence. Multiply measured flux and its uncertainty by this model. This retains fractional noise and tests downstream processing only. Assume no residual dilution. No injected flux enters archived files.
* Apply the same [sector-wise 0.75-day median preprocessing](../src/exoseeker/science.py) to masked data with and without injection. The filter counts retained samples and splits gaps longer than 0.2 d, so short masks can broaden its effective time window. Fit the strongest weighted BLS peak per sector and jointly. The small experiment uses 1–8 d, initial durations 1–5 h in hourly steps, frequency factor 2, phase oversampling 5 and the pipeline's local refinement. This differs from both the worker defaults and the future [hypothesis A](../research/feasibility_report.md).
* A recovered peak must be within 0.2% of the injected period, track the first and last observable mid-times to half a true duration under one cycle assignment, and have at least three observable events. Each requires ≥50% in-transit coverage plus a sample on each side between half and one duration from the center. Half and double periods are tracked separately. Disallow matches also present before injection. The separate-sector comparison counts a recovery if at least one sector passes. No calibrated significance threshold is applied.

## Measured development result, 2026-12-19 UTC

After quality selection, 18,299 and 12,855 samples remained in sectors 2 and 3 respectively. The ephemeris mask left 12,974 and 9,049. The table reports all five trials. Depth is maximum sampled injected dimming. Retention compares the mean fractional dimming between the two detrended versions with the original mean injected dimming on the same in-transit samples. This differs from the fitted box depth.

|Radius ratio|Period (d)|Depth (ppm)|Mean retained|Observable events S2 + S3|Joint peak (d)|Either sector recovered|Joint recovered|
|---:|---:|---:|---:|---:|---:|---|---|
|0.010|2.68123|109|84.8%|4 + 4|1.88375|No|No|
|0.015|2.33803|254|85.8%|1 + 8|1.88526|No|No|
|0.025|3.58077|625|88.2%|3 + 2|3.58088|Yes, S2|Yes|
|0.040|7.42931|1,653|91.4%|1 + 1|7.42940|No|No|
|0.065|6.59242|4,504|96.4%|0 + 0|6.59253|No|No|

**One of five recovered in both comparisons.** The uninjected joint peak at 1.88375 d lies near twice the known period and competes with the weakest injections. Its origin is unresolved. In the two deepest trials the joint period was accurate but too few events met the preset coverage rule. In the last trial, all eight predicted mid-times within the span had substantial in-transit samples yet no retained samples in the required post-transit interval. This makes the cost of the mask and coverage rule visible. No cuts were adjusted.

A single host, five deliberately different injections, repeated noise, no held-out set and no false-alarm calibration preclude a population completeness estimate, a sensitivity advantage or any candidate claim. Future tests should measure how masks and residual orbital modulation interact with period and phase on separate hosts, with the null and labeled controls in the [selection protocol](../research/target_selection_strategy.md).

## Reproducibility check

The explicit FITS run took 32.04 s and the identical five trials repeated via `--objects data/objects` took 30.19 s on the local M2. Python 3.12.13, NumPy 2.5.5, SciPy 1.18.1, Astropy 8.0.3 and batman-package 2.5.3 were used. Serializing the parsed `trials` arrays with Python `json.dumps(trials, sort_keys=True).encode()` gave identical SHA-256 `c21d7b13f47f8e16743c264de5ad39fa4e914b9f292710d51917287eaaf50a34`. UTC metadata and wall times differ. Floating-point differences are possible on other machines. Separate checks exercised rejection of a wrong-sector file, offset epoch, two-event window and half/double aliases, and acceptance of an exact three-event match.

## Post hoc residual check · 2026-12-19

Run `.venv/bin/python experiments/window_check.py` on the same objects.
This follow-up inspects the uninjected residual after seeing the trials.
It changes neither the original search nor the recorded success rule.
The injection grid begins at 1 d, above the known 0.94145223 d period.
Consequently a recurrence every other orbit is in range even though the
fundamental period is excluded.

At each frequency f, compute the unweighted sampling window as the magnitude
of the mean of exp(−2πif[t−epoch]). Fit a constant, sine and cosine to
masked detrended flux with inverse-variance weights. Report the fitted
sinusoidal semi-amplitude, not a significance. Frequencies below are in
multiples of the known orbital frequency.

| Frequency | Quality-only window | Masked window | Masked flux semi-amplitude (ppm) |
| ---: | ---: | ---: | ---: |
| 0.4997754 (BLS peak) | 0.01595 | 0.01458 | 9.81 |
| 0.5 | 0.01582 | 0.01436 | 10.26 |
| 1 | 0.00256 | 0.00347 | 158.47 |
| 2 | 0.00296 | 0.35835 | 173.08 |
| 4 | 0.00324 | 0.21762 | 103.61 |

The window changed most at twice the orbital **frequency**, distinct from
the BLS maximum near twice the orbital **period**. For the winning 5 h box
at 1.88375058 d, 24 windows contained original quality-selected data. Of
1,197 retained samples inside the boxes only **30** lay in their central
halves. The box statistic is driven mainly by samples near the edges.
Subtracting a simultaneous weighted constant and sinusoidal terms at one
and two orbital frequencies moved the maximum to 5.53313 d and changed
the top formal depth SNR from 18.54 to 11.36. This demonstrates sensitivity
to the nuisance model. It does not establish causality or a new planet.
The second peak is another unvetted maximum. Do not tune away failures
using these same observations as evaluation data.
