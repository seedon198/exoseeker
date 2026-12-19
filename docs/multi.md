# TOI-270 iterative BLS validation

## Pre-acquisition protocol · 2026-12-19 UTC

Use the named system TOI-270 (TIC 259377017) with three transiting planets
b, c and d as an independent development control. This is one deliberately
chosen positive example. The detector has no access to the catalog periods,
epochs or radii. The planned number of passes uses prior knowledge of
multiplicity. This cannot estimate how often an unknown system would be
found.

The [frozen design](../config/multi.json) fixes all product names,
labels, sectors and settings. The host is disjoint by TIC from earlier
controls, the pilot and the calibration hosts. Read the exact BJD-TDB
ephemerides from the [NASA PS table](https://exoplanetarchive.ipac.caltech.edu/overview/TOI-270)
rows for [Günther et al. 2019, Nature Astronomy 3, 1099–1108](https://doi.org/10.1038/s41550-019-0845-5).
Use the original linear ephemerides for this short-baseline comparison.
The near-resonant periods make this a useful test of confusion with
harmonics. Linear epochs cannot represent all transit timing variations.
See [Kaye et al. 2022, MNRAS 510, 5464](https://ui.adsabs.harvard.edu/abs/2022MNRAS.510.5464K/abstract).
Controls and predictions have overlapping observational inputs.

* [MAST](https://mast.stsci.edu/) CAOM metadata and NASA PS accessed
  2026-12-19 UTC. Store the exact TAP URL and response hashes. Use
  [two-minute SPOC light curves](https://heasarc.gsfc.nasa.gov/docs/tess/data-products.html)
  in Sectors 3, 4 and 5. Require public SPOC CAOM entries, full padded
  FITS checksum, correct TIC, sector, 120 s cadence and SHA-256 pins.
  At most three unique files, 4 MB each. Reserve 1 GiB disk. Run one
  thread with one transfer at a time and no other targets.
* Apply the existing [quality filtering, gap-aware median detrending
  and box search](../src/exoseeker/science.py) to PDCSAP. Normalize
  each sector separately once, then join by observation time. Keep
  the original gap pattern and do not detrend between passes.
* Perform exactly three searches from 1–15 d with the frozen coarse
  duration grid (1 to 3 h in 0.5 h steps). Standard fine refinement
  covers 1 to 5 h. After each of the first two peaks mask all cadences
  within ±0.75 fitted durations of any predicted event of that peak.
  Never use a reference period for a mask. Preserve the masks and all
  peaks, even if flagged. No SNR acceptance threshold or fourth pass.
* Score only after all passes. Count a label once if the fitted
  period agrees within 0.2%, at least three events have at least three
  cadences, and both the earliest and latest sampled midpoints are
  within 20 min of the reference ephemeris. Only a fundamental can
  count. Record half and double coincidences for inspection. Count
  ambiguous matches, repeated matches and unmatched peaks separately.
  An unknown peak may be a processing artifact. Never promote it.
* Report the three outcomes and a phase-folded plot with no claim of
  survey sensitivity, independent confirmation, calibrated significance
  or superiority. No tuning is permitted after viewing these controls.

## Measured results · 2026-12-19 UTC

The [protocol](../config/multi.json) was committed in `a11e0d9` before
acquisition. The [product hashes](../config/multi_pins.json) and
[search code](../experiments/multi/search.py) were committed in
`cb230d5` before the first pass. Three verified files totaled 5,820,480
bytes. The combined curve contained 44,553 quality-selected samples over
77.7237 days. All three known ephemerides met the frozen match rule. There
were no misses, ambiguous or repeated matches, or unmatched peaks in the
three planned passes.

| Pass | Control | Reference period (d) | Fitted period (d) | First / last residual (min) | Sampled events | Box depth (%) | Box width (h) | Points masked after pass |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | TOI-270 c | 5.660172 | 5.66023222 | −0.96 / +0.17 | 11 | 0.3413 | 1.5 | 738 |
| 2 | TOI-270 d | 11.380140 | 11.38037063 | −1.65 / +0.35 | 6 | 0.2536 | 2.0 | 537 |
| 3 | TOI-270 b | 3.360080 | 3.36007899 | −1.00 / −1.03 | 17 | 0.0859 | 1.3 | 0 |

The [scoring and plotting code](../experiments/multi/report.py) produces
`results/multi/folded.png` and `results/multi/report.json`. The original
report SHA-256 was
`598ff692820c468a7140441822bf55284c737a1f4e0df3c5a39f670c3dabf96e`.
The plot shows ±4 hours from fitted event centers, six-minute medians
with at least three samples and the measured box width. Displays scale
vertically by panel using the 0.5th and 99.5th percentiles and fitted
depth with padding. Extreme individual samples may be outside the visible
limits. This display choice does not affect searches.

The last pass recovered the shallowest fitted peak after excluding
1,275 points. The three measurements use related samples. Transit
overlap, stellar and detector noise, masking geometry and simple box
shapes may bias results. The original midpoints are linear ephemeris
predictions. Endpoint residuals describe the fitted periodic sequence,
not independent timing measurements. Absence of the development flags
on all three peaks establishes no false-positive bound. This experiment
does not determine whether masking outperforms a physical subtraction,
or whether the third peak would survive a survey-wide false-alarm cut.
Reserve fresh hosts for independent calibration and evaluation.

## Reproduction

Use the [locked install](installation.md) in this checkout. Use the
original version for an exact rerun if the source files or lock change.
The first command below sets thread limits for these processes.

```sh
export PYTHONPATH=src OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
.venv/bin/python -m experiments.multi.search --download
.venv/bin/python -m experiments.multi.report
EXOSEEKER_MULTI=results/multi .venv/bin/python -m pytest -q tests/test_multi.py
```

The optional download uses the [restricted transfer helper](../experiments/pilot/fetch.py)
with only the three frozen TOI-270 product identities. Omit `--download`
when offline. The search maintains separate checksummed pass files.
Each stores its parent hash, time-ordered input mask hash and newly
removed half-open ranges of indices into the **original combined curve**.
Restarting prepares the input curves and replays the masks, skipping
completed BLS calls. A changed recipe, mismatched file or corrupted
parent fails closed. For a deliberate clean replay pass a fresh
`--output DIRECTORY` to both commands. Compare signals and masks across
fresh runs because runtime and timestamps will change.

Keep the ignored `results/multi` directory or its [verified study
archive](operations.md). The original files have also been attached to
the local store and included in the 18:31:35 UTC snapshot. It includes the original `ps.csv`, TAP URL, CAOM
inventory and FITS files. A fresh download reacquires only the three
FITS products. Tests using `EXOSEEKER_MULTI` require the prior metadata
snapshots for independent label verification. The metadata queries are
`exoseeker.archive.inventory(259377017)` serialized with sorted JSON keys
and the TAP URL embedded in the protocol. Later query results can change.

The local single-threaded calculation completed at 18:21:50 UTC on the
M2. Search plus flagging took 9.91, 9.84 and 9.68 seconds, excluding
download, preparation and plotting. All five tests passed in 0.94 s
with the original inputs enabled. These included restoring all three
measurement checkpoints into scratch space and reproducing the report
and plot without BLS calls. A separate isolated restart retained the
first two checksums and reconstructed the third signal exactly in
9.68 seconds of search and flagging. The plot was inspected locally.
No live job, candidate or review record was created.
