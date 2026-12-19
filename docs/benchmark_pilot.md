# Held-out TESS pilot v1

## Frozen design · 2026-12-19 UTC

This preliminary **validation** compares a label-blind search with 12
external catalog ephemerides. Fix [names, inputs, split, source URLs,
snapshots and settings](../config/pilot.json) in Git before acquiring
any pilot light curves. These targets are held out from development
TICs 8989778, 9054370, 100100827 and 402026209. No calibration sample
is used here. On opening these results, retire these twelve hosts from
future independent method evaluation. This is an internal pre-registration
by commit order without an external timestamp.

### Selection before photometry

* Six purposively selected planet hosts spanning WASP-5 b, WASP-6 b,
  WASP-62 b, HD 219666 b, HD 15337 b and L 98-59 c. This includes
  larger transits and challenging smaller planets in multiple systems.
  Use the first public two-minute sector among 1–3 and one preselected
  planet per TIC. Select the most recently updated [NASA PS](https://exoplanetarchive.ipac.caltech.edu/docs/API_TD_columns.html)
  row for each named planet containing period, epoch and the exact
  BJD-TDB label. Break ties by lexicographically last reference string.
  Reference publication links, dates of row updates, [TAP](https://exoplanetarchive.ipac.caltech.edu/docs/TAP/usingTAP.html)
  queries and response SHA-256 values are frozen with the inputs.
* Six EB controls from [Prša et al. 2022, MAST TESS-EBs v1.0](https://archive.stsci.edu/hlsp/tess-ebs)
  ([data DOI](https://doi.org/10.17909/t9-9gm4-fx30)). Select signal 1,
  light curve file source, Sector 2 included, period 0.6–6 d inclusive,
  ascending numeric TIC, excluding development stars. Remove any PS
  host before taking six. The fourth eligible TIC 25155310 was
  excluded because it hosts WASP-126 b with the same period. The
  [TOI table](https://exoplanetarchive.ipac.caltech.edu/docs/API_TOI_columns.html)
  lists it as KP and TIC 9727392 as FP. PS or TOI absence cannot
  authenticate a binary. Interpret tabulated bjd0 as BTJD under the
  documented [time convention and caveat](scientific_methods.md).
* Verify filenames against [MAST sector manifests](https://archive.stsci.edu/tess/bulk_downloads/bulk_downloads_ffi-tp-lc-dv.html)
  read as text. Use only [SPOC two-minute light curves](https://heasarc.gsfc.nasa.gov/docs/tess/data-products.html).
  Each raw product must pass the existing full padded FITS checksum,
  identity and time checks. Record exact SHA-256 before analysis.
  Restrict to one serial download at a time, one file per TIC, 4 MB
  each, at most 48 MB of unique FITS, ≥1 GiB free space. One serial
  BLS search per host, estimated 2–5 seconds per host from initial
  controls. No pixel data or additional targets. Failed acquisitions
  remain pending. Never substitute a host or omit a negative outcome.

### Frozen end points

1. For every input, run the exact [development preprocessing, BLS and flag
   code](../src/exoseeker/science.py), with no references passed into
   these functions. One highest-likelihood peak per target over 0.5–8 d.
   Flags are odd/even mismatch, strong half-phase dip, deep eclipse or
   fewer than three sampled events. Preserve all flags with the peak.
   No threshold on SNR. Record each blind result before scoring any.
   Catalog choices are visible to the analyst. Only the software's
   measurement and flagging pass is blinded.
2. An ephemeris match requires at least three events with three or
   more samples each. Require relative period error ≤0.002 and
   agreement at **both** the first and last measured event. For planets
   allow the fundamental only and ≤20 min from a reference center.
   For EBs allow half, equal and double periods and residuals within
   one fitted width of either eclipse at phases 0 and 0.5. Preserve
   aliases separately. These intentionally different association rules
   follow the initial control tolerances. Neither depth nor duration
   recovery is claimed. Eccentric secondaries may be missed.
3. Report matched and matched-without-flags counts among all six planets.
   Report matched and matched-with-flags counts among all six catalog
   binaries. Report unflagged fraction among matched binary peaks as
   a diagnostic of leakage. An unmatched peak is unresolved and never
   a successful rejection. A flag only triggers investigation.
   No changes to live cuts follow from the pilot.
4. Report [Wilson 95% score intervals](https://doi.org/10.1080/01621459.1927.10502953)
   per host as descriptive binomial uncertainty. For six independent
   Bernoulli observations even 6/6 gives a lower bound near 0.61.
   A planning calculation for a 0.05 half-width at proportion 0.5
   gives about 385 independent hosts per class by the normal approximation
   before accounting for selection or clustering. Here we test execution
   and failure modes only. Purposive selection, shared sectors and
   catalog labels derived partly from these data preclude survey
   completeness, precision or general false-positive rate estimates.
