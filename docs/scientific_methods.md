# Scientific methods and validation evidence

The [validation studies](#validation-studies) use distinct endpoints. Keep
their numerators and denominators separate. Source access and measurements
below are dated 2026-12-19 UTC.

## Development control protocol v1

See the
[measured table](implementation_status.md) and [injection experiment](../experiments/README.md).
This is an end-to-end check on selected, high-amplitude, short-period signals.
No thresholds here are calibrated for discovery.

### Selection and provenance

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

### Measurement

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

### Inference boundary

The control BLS pass supplies no empirical trial correction, astrophysical
radius estimate, robust period uncertainty, transit timing variation fit,
pixel localization or comprehensive false-positive assessment. No absence-based novelty or confirmation inference
is permitted. The [experiment](../experiments/README.md) injects integrated
models into actual PDCSAP before local detrending. It cannot measure extraction
or SPOC preprocessing losses. The [target protocol](../research/target_selection_strategy.md)
requires independent calibration and untouched evaluation hosts.

### Development diagnostics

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

## Validation studies

### Interpreting an outcome

A **sampled event** only demonstrates time coverage inside a box.
A **trigger** clears a study's score and coverage requirements.
A **recovery** also matches a predeclared ephemeris by that study's rules.
A **flag** calls for inspection. For example, a matched binary can escape
every flag. Catalog membership can disagree with a physically plausible
classification. [Cross-checks on WASP-18](catalogs.md) and the pilot below
illustrate both errors. No result here measures the probability that an
individual signal is planetary.

| Study | Unit of evaluation | What was withheld from the detector |
| --- | --- | --- |
| [Blinded pilot](benchmark_pilot.md) | One peak on each of 12 new TICs, six planets and six catalog binaries | Class, reference period and epoch during BLS and flagging. All measurements were saved before scoring. |
| [TOI-270](multi.md) | One host, three successive peaks on overlapping observations | Reference periods and epochs during search and masking. The number of passes was known. |
| [Paired injections](paired_trials.md) | 80 artificial transits in two previously examined light curves, plus 20 controls | Injected truth during preprocessing and BLS. Both arms used the known host's ephemeris. |
| [Conditional calibration](calibration.md#completed-run--2026-12-19-204601-utc) | 4,638 paired trials on those same two hosts | Evaluation draws and injected signals during threshold fitting. |

All inspected targets are now development examples for future method
changes. The pilot was held out for its original fixed test only. TIC
separation alone cannot rule out blended sources. Follow the
[host and aperture partition rules](../research/target_selection_strategy.md)
before independent survey evaluation. Separate synthetic artifacts and
known-system controls from new observational detections.

### Ephemeris association and false passes

The [pilot design](../config/pilot.json) preserves the original period
tolerance and requires agreement at the first **and** last sampled
midpoints, with at least three sampled events. For planets the maximum
timing residual is 20 minutes. For binaries test phase 0 or 0.5 within
one measured duration, admitting half and twice the period. The pilot
does not impose the development controls' depth and duration error cuts.
Six of six planet ephemerides matched without flags. Five of six binary
ephemerides matched, including two half-period aliases. Four of six both
matched and raised a flag. TIC 9727392 matched without a flag. TIC
25078924 remained unresolved. Thus **1/5 matched binaries escaped**, with
a descriptive 95% Wilson interval of 3.6–62.4%. The unresolved peak
cannot count as a rejection. See the [complete table and selection
caveats](benchmark_pilot.md).

For [TOI-270](multi.md), detrend Sectors 3–5 separately, combine, then
run three 1–15 d searches, dropping samples within 0.75 fitted durations
either side of each earlier predicted center. A label can count once.
The successive matches were c, d, then b. The final pass used 43,278
of 44,553 samples. These peaks share noise and the later searches depend
on the earlier masks. Any future alert rule must calibrate the complete
sequence including the stopping rule and all searched grids.

### Measuring the costs of removing a known signal

The [first five injections](mask_comparison.md) motivated a separately
[frozen paired experiment](../config/paired_trials.json). Preserve both
records. The latter compares exclusion before median filtering with
leave-one-orbit-out phase template subtraction after filtering. It changes
the available timestamps and baseline estimates together. The experiment
uses exposure-integrated transit models on real photometry before local
detrending. A trigger requires a peak with formal SNR ≥10 and at least
three observable fitted events. For recovery, also require three observable
injected events on that arm, period and endpoint agreement, and no
matching uninjected maximum. An observable event requires at least half
the nominal in-box time and sampled shoulders on both sides.

The [80-pair record](paired_trials.md) gives 22 recoveries with masking
and 34 with subtraction. Among 68 cases with adequate coverage in both
arms the counts were 22 and 29. Five of the 12 subtraction-only
recoveries lacked three observable events after masking. Subtraction
retained less depth on common timestamps in 60/80 cases. The two hosts
also gave 6 versus 10 triggers across 20 no-injection stress comparisons.
The fixed SNR cut therefore compared different realized trigger loads.
These counts include unmodified, inverted and block-sign series from
the same hosts. They cannot serve as independent negative stars.

The [calibration protocol](../experiments/calibration/design.json) replaced
the fixed SNR cut with a threshold for each host and method. Each threshold
was the 50th highest score among 999 sign transformations. A trigger required
strict exceedance. The experiment froze all four thresholds before testing
1,000 fresh sign transformations per host and 640 paired injections in
total. The [5% rank argument](calibration.md) concerns exchangeable
transformations conditional on the original series.

In the [completed run](calibration.md#completed-run--2026-12-19-204601-utc),
masking recovered 196 of 640 injections and subtraction recovered 262.
Subtraction also triggered more often on the sign controls for both stars.
Only 542 trials had at least three observable events under both methods.
Those trials gave 196 recoveries with masking and 226 with subtraction.
Repeated draws on two stars cannot supply independent host calibration.
These results cannot establish a sensitivity gain at a matched trigger
rate. See the [checkpoint protocol](calibration_store.md) for how to
distinguish partial progress from a final result.
