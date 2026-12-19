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
