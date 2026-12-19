# A catalogued TESS instrumental false alarm

## Protocol frozen on 2026-12-19 UTC before photometry acquisition

Does the [pilot detector](benchmark_pilot.md) select the catalogued
false-alarm ephemeris of TOI-1646.01 in Sector 18 as its strongest peak?
If it does, would the original morphology and event-count flags send
the peak for review? This is one deliberately selected development case.

### Why this event

* The [ExoFOP TOI table](https://exofop.ipac.caltech.edu/tess/json/tois.csv)
  gives TESS disposition IS and TFOPWG disposition FA for TIC 387527558.
  [Guerrero et al. (2021), Table 1](https://doi.org/10.3847/1538-4365/abefe1)
  defines IS as instrument noise or systematics, distinct from stellar
  variability and eclipsing binaries. [MIT's vetting documentation](https://tess.mit.edu/toi-releases/tess-exoplanet-vetter-tev-website/)
  explains updates after follow-up, including false alarms. No mechanism
  is specified for this particular event. The catalog labels share
  provenance and do not independently establish a physical origin.
* Read only bytes 0–1,499,999 of the public ExoFOP file on 2026-12-19 UTC.
  Among rows marked both IS and FA choose an isolated SPOC sector with
  a finite period inside the existing grid, no explicit competing
  astrophysical explanation in the comments and no host overlap with
  the controls, pilot, multi-planet or single-event experiments. Selection
  was purposive. The [reference](../config/instrumental_reference.json)
  preserves the selected fields and hashes of the prefix and original
  CSV row without line ending. It was alerted in 2020 and the row last
  modified in 2025. No DVT, centroid or neighboring-star evidence was read.
* Two additional metadata requests, a [MAST CAOM](https://mast.stsci.edu/api/v0/invoke)
  inventory of TESS SPOC TIC 387527558 and a HEAD request to the
  [single public object](https://stpubdata.s3.us-east-1.amazonaws.com/tess/public/tid/s0018/0000/0003/8752/7558/tess2019306063752-s0018-0000000387527558-0162-s_lc.fits),
  gave observation 27598858 at 120 s and 1,785,600 bytes. Freeze
  [its identifier, size and ETag](../config/instrumental.json). Verify
  SHA-256 after transfer and before measurement, FITS checksums, target,
  cadence and barycentric time. Allow one FITS product only, one CPU
  thread, no target or sector substitution, no live database writes.

### Frozen test

1. Call [pilot.measure](../experiments/pilot/run.py) exactly once on the
   original product. Save the blind result before scoring. The software
   passes no labels to the detector. The analyst knows the label.
   Use quality 0 PDCSAP, the 0.75 d median trend with 0.2 d gap splitting,
   one strongest BLS peak from 0.5–8 d with 1–5 h boxes, local refinement
   and the original flags. Apply no SNR cut or targeted period fit.
2. Use the pilot fundamental association rule. Require at least three
   sampled windows (at least three points per window), period error
   ≤0.002 relative and both first and last measured centers within
   20 min of a catalog center. Treat the listed BJD as BJD TDB for
   comparison. Preserve signed residuals. Compare half and double
   periods as diagnostics only, wrapping the center offsets on the
   shorter of the reference and hypothesized periods. Report such
   aliases separately even if flagged.
3. A matched unflagged peak is a failure of flagging on this event. A
   matched flagged peak receives scrutiny. An unmatched peak leaves the
   rejection test unresolved. No case establishes absence of planets,
   a population false-alarm rate or a calibrated probability.
4. After saving the blind peak, count quality-filtered samples in each
   catalog-duration box centered within the retained baseline. Report
   the median fractional depth relative to the detector trend per
   window. This is a diagnostic for gaps and inconsistent dips with
   no impact on the association rule. Do not tune the search or
   assign a mechanism based on these windows.

## Observed outcome on 2026-12-19 UTC

**Unresolved.** The strongest peak was unflagged and failed to match
the catalogued event or either tested harmonic. This case supplies
no evidence that the vetter can reject an instrumental false alarm.
The unmatched peak also remains unclassified.

The protocol commit was `9fa5855`. A single transfer at 18:35:53 UTC
matched the ETag and verified FITS checksums. The frozen
[runner](../experiments/instrumental/run.py) and SHA-256 pin were
committed in `2fe5a8d` before the blind pass completed at 18:37:06 UTC.
The downloaded SPOC product has DATA_REL 73 and PROCVER
`spoc-5.0.97-20230811`. The 2020 alert predates this processing version.
Differences between historical and current reductions were not measured.

| Quantity | Sector 18 result |
|---|---|
| Retained cadences | 14,842 of 17,554 over 23.52479 d |
| Strongest peak | 0.75469845 d, epoch 2458791.32067743 BJD TDB |
| In-box flux decrement | 0.1451% with formal white-noise standard error 0.0111 percentage points |
| Box width | 5 h, at the upper search boundary |
| White-noise depth SNR | 13.09, uncalibrated |
| Sampled windows | 29, including a partial first window with nine points |
| Catalog period | 3.62390901 ± 0.00274763 d |
| Fundamental period error | −79.17% |
| Fundamental endpoint residuals | +124.6 and +2,503.8 minutes |
| Relative error at half and double | −58.35% and −89.59% |
| Detector elapsed time | 0.665 s |

The selected period lies close to the 0.75 d detrending scale. No
causal inference follows from the proximity. A boundary-width peak
and a first box extending beyond the first retained cadence call for
particular caution. Searching many periods and durations on potentially
correlated noise also limits interpretation of the formal uncertainty.

### Coverage at the catalog ephemeris

At the catalog width of 2.6568 h, the pipeline retained five of six
expected windows. The missing window offers no evidence about the
presence of a dip. Positive values below mean fainter than the trend.

| Nominal center BTJD | Samples | Median depth (%) |
|---:|---:|---:|
| 1794.10336 | 80 | +0.0499 |
| 1797.72727 | 80 | +0.0786 |
| 1801.35117 | 0 | unavailable |
| 1804.97508 | 80 | −0.2452 |
| 1808.59899 | 80 | −0.1597 |
| 1812.22290 | 80 | +0.1565 |

These are nominal boxes with no adjustment for accumulated timing error
or transit shape. They cannot distinguish pipeline changes, correlated
noise, contamination or other explanations. The next validation design
should include independently documented mechanisms, matched product
versions and multiple hosts. Preserve this host for development only.

### Reproduction

Run in the locked checkout. The first command can retrieve only the
pinned product if missing. The remaining commands operate offline.
The blind command verifies and reuses an existing matching result.

```sh
export PYTHONPATH=src OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
.venv/bin/python -m experiments.instrumental.run fetch
.venv/bin/python -m experiments.instrumental.run blind
.venv/bin/python -m experiments.instrumental.run score
EXOSEEKER_TEST_DATA=data .venv/bin/python -m pytest -q tests/test_instrumental.py
```

Six fixture and configuration tests passed with the optional offline
check skipped first. Enabling the local evidence check gave seven passes.
It verifies the saved peak, restores the diagnostic calculation from
the observation and checks that the score reproduces byte for byte.
It does not invoke another BLS search. Reacquisition from an empty cache
via the wrapper was not tested. The original transfer used the same
pilot transfer routine before the local SHA-256 was known.

The receipt, FITS and partial catalog snapshot are under
`results/instrumental/`. Keep a separate copy for archival purposes.
The score depends on the immutable extracted reference fields. The
upstream CSV changes with time. File hashes below cover the exact bytes
of this run, including timestamps in the blind record.

| Artifact | SHA-256 |
|---|---|
| Product | `83133bf1a1ea2954d5327769ec0a38e7d850bc8cac535f831b468ddb2ad1f602` |
| Recipe directory | `5ab62a7355dac9fead534c9295a9c7d09270e48ff87dba1aba5d74787e6c1b9f` |
| result-387527558.json | `df34a58810cca6cdafa2747882d333d274fcce672865f6c48529c6dd03e29a3f` |
| score.json | `feb2dce97b9d1a797f53ea1af2e56ed5c339ce497c6f8a35b0690e80516d1280` |
