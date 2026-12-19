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
