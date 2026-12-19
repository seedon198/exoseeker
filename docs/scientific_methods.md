# Development control protocol v1

Access date for all sources below is 2026-12-19 UTC. See the
[measured table](implementation_status.md) and [injection experiment](../experiments/README.md).
This is an end-to-end check on selected, high-amplitude, short-period signals.
No thresholds here are calibrated for discovery.

## Selection and provenance

* [MAST bulk index](https://archive.stsci.edu/tess/bulk_downloads/bulk_downloads_ffi-tp-lc-dv.html)
  and sector manifests for [2](https://archive.stsci.edu/missions/tess/download_scripts/sector/tesscurl_sector_2_lc.sh)
  and [3](https://archive.stsci.edu/missions/tess/download_scripts/sector/tesscurl_sector_3_lc.sh)
  supplied the SPOC two-minute products. Inspect filenames without executing
  remote shell scripts. The [pins](../src/exoseeker/controls.json) are SHA-256
  measurements of retrieved bytes, not independent signatures. Every FITS
  header reports DATA_REL 42. Sector 2 PROCVER is spoc-5.0.11-20200915,
  sector 3 spoc-5.0.20-20201120. Report provenance includes the observed
  sector, camera, CCD, coordinates, stellar estimates and crowding metadata.
* [NASA Exoplanet Archive PS](https://exoplanetarchive.ipac.caltech.edu/docs/API_TD_columns.html)
  gave the WASP-18 b row from [Cortés-Zuleta et al. 2020](https://ui.adsabs.harvard.edu/abs/2020A&A...636A..98C/abstract)
  and WASP-4 b from [Sanchis-Ojeda et al. 2011](https://ui.adsabs.harvard.edu/abs/2011ApJ...733..127S/abstract).
  Use [TAP](https://exoplanetarchive.ipac.caltech.edu/TAP/sync) and the query
  below. Select these particular references to retain a common BJD-TDB scale
  and nonempty duration and depth. WASP-4's default row lacked an epoch.
  Treat the historical linear predictions as coarse benchmarks only.
* [Prša et al. 2022 TESS-EBs v1.0](https://archive.stsci.edu/hlsp/tess-ebs)
  supplied signal 1 for TIC 9054370 and TIC 8989778. The [CSV](https://archive.stsci.edu/hlsps/tess-ebs/hlsp_tess-ebs_tess_lcf-ffi_s0001-s0026_tess_v1.0_cat.csv)
  SHA-256 was 97e81f6c01716a431379ab6bd37d1182b611a485107110e0eba830f817ba7a8f.
  The [readme](https://archive.stsci.edu/hlsps/tess-ebs/hlsp_tess-ebs_tess_lcf-ffi_s0001-s0026_tess_v1.0_readme.txt)
  calls bjd0 barycentric days without spelling out the offset. Interpret
  1357.135305 and 1354.732595 as BTJD for these controls, consistent with
  the observed Sector 2 windows. This time-scale assumption needs independent
  verification before extending to other rows or doing precision timing.
  The controls were chosen for visible binary signatures in the catalog.
  Catalog agreement is a cross-check with shared input data.

```sql
SELECT pl_name,tic_id,pl_orbper,pl_tranmid,pl_tsystemref,
       pl_trandur,pl_trandep,pl_refname
FROM ps WHERE pl_name IN ('WASP-18 b','WASP-4 b')
AND pl_tsystemref='BJD-TDB'
```

## Measurement

1. Verify the pinned content and FITS structure. Check each complete, padded
   HDU using the [NASA registered checksum convention, July 2007](https://fits.gsfc.nasa.gov/registry/checksum.html).
   Sum big-endian 32-bit words in a 64-bit accumulator under the file size
   cap. Require a nonzero total divisible by 2³² − 1. Verify DATASUM where
   supplied. Check telescope, TIC, sector, flux units, nominal cadence and
   time metadata against the input contract.
2. Use the existing barycentric TIME values in TDB days. Add the validated
   BJDREF of 2457000 only for full epochs. Preserve original SAP and PDCSAP
   in the FITS. Use PDCSAP_FLUX and PDCSAP_FLUX_ERR in electrons per second,
   QUALITY exactly zero, finite values and positive errors. Reject duplicate
   or decreasing good times. Split gaps over 0.2 d. Divide flux and errors by
   a reflected median in an odd sample window nearest 0.75 d at the nominal
   cadence, shortened in small segments. Combine in time order. This treats
   the trend as fixed. Masking and small gaps change effective filter width.
   No extra rejection of negative excursions. No independent correction for
   dilution, discontinuities, flares, exposure smearing or residual variability.
3. Run weighted [Box Least Squares](https://doi.org/10.1051/0004-6361:20020802)
   using [Astropy 8.0.3](https://docs.astropy.org/en/stable/api/astropy.timeseries.BoxLeastSquares.html).
   The likelihood search spans 0.5–8 days and durations 1, 1.5, 2, 2.5, 3,
   4 and 5 hours. Frequency factor 2 and duration oversampling 10. Refine
   the strongest peak within two bins each side using 81 trial periods,
   1–5 h widths in 0.1 h steps and oversampling 30. The grid is independent
   of the reference ephemeris. A peak is always returned on valid inputs.
   A sampled event means at least three points inside a predicted box, not
   an independent detection. Plot axes and CSV use BTJD, relative flux,
   normalized errors and days. The plots show the coarse periodogram.
4. Compute descriptive flags before comparison. Flag an odd/even difference
   above both five formal combined errors and 5% of depth, a half-phase dip
   above both five errors and 20% of depth, a depth over 5%, or fewer than
   three sampled windows. Missing estimates do not establish a clean result.
   White-noise depth SNR ignores correlated noise and period selection.
   Neither the SNR nor ranking by maximum likelihood is a probability.
5. The planet control rule requires at least three windows, relative period
   error ≤0.2%, absolute epoch error ≤20 min modulo the reference period,
   and relative box width and depth errors each ≤35%. These are engineering
   tolerances. A box width can exclude substantial ingress and egress, and
   archive depth conventions can differ. Never use these tolerances as a
   discovery rule. EB controls require the same host, period agreement within
   0.2% at half, equal or double the catalog period and timing within one
   measured width of phase 0 or 0.5. Such coincidences outside these labeled
   controls would require review. They do not exclude another planet on the host.

## Inference boundary

There is no empirical trial correction, astrophysical radius estimate, robust
period uncertainty, TTV analysis, pixel localization or comprehensive false
positive analysis yet. No absence-based novelty or confirmation inference
is permitted. The [experiment](../experiments/README.md) injects integrated
models into actual PDCSAP before local detrending. It cannot measure extraction
or SPOC preprocessing losses. The [target protocol](../research/target_selection_strategy.md)
requires independent calibration and untouched evaluation hosts.

## Development diagnostics

For each sampled BLS center and fitted width D, the [coverage job](../src/exoseeker/diagnostics.py)
requires at least three good photometric samples in each of the central
±0.25 D and the two flanks 0.65–1.15 D from center. For relative photocenter
offsets require three finite MOM_CENTR1/2 pairs per interval too. Subtract
the line interpolated between flank coordinate medians at the central
median time. Report sector medians and median absolute deviations in
millipixels. Missing coordinates remain unknown. This check leaves the
original searches and selection rule unchanged.

Separate experiments evaluate [TLS](tls.md), [alternative filtering](detrending.md),
[physical fits](fits.md), [known-signal subtraction](mask_comparison.md),
[Gaia neighbors](gaia.md) and [pixel difference images](pixels.md).
See [catalog checks](catalogs.md) for association rules. These tests share
the development observations. They cannot establish a false-alarm rate or
independent confirmation.
