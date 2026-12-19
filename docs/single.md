# A long transit in a single TESS sector

**Prespecified 2026-12-19 UTC before light-curve retrieval.** The aim is
to recover one already published transit with an algorithm independent of
the periodic search. The question is whether the strongest surviving PDCSAP
dip in Sector 19 lands within two hours of the published center and 35%
of the total duration. Keep failures and weaker matches separately.
This is a deliberately selected, previously published development example.
Knowledge of its approximate duration informed the broad search range.
Only the algorithm is blind to the external reference.

## Sources and bounds

[Dalba et al. (AJ 163, 61, February 2022)](https://doi.org/10.3847/1538-3881/ac415b),
[repository copy](https://authors.library.caltech.edu/records/be9x2-j1f23),
describe a single event on TIC 298663873 (TOI-2180 b) in Sector 19,
using the two-minute SPOC light curve. The published orbital solution
also used radial velocities. The [NASA Exoplanet Archive](https://exoplanetarchive.ipac.caltech.edu/overview/TOI-2180%20b)
lists multiple timing solutions. Freeze its discovery column as the
[external test reference](../config/single_reference.json), 2458830.7652
BJD TDB and 24.096 h, without passing an ephemeris to the detector.
Access date for these sources and the [TESS product guide](https://heasarc.gsfc.nasa.gov/docs/tess/data-products.html)
was 2026-12-19 UTC.

The [protocol](../config/single.json) permits one [public SPOC product](https://mast.stsci.edu/api/v0.1/Download/file/?uri=mast:TESS/product/tess2019331140908-s0019-0000000298663873-0164-s_lc.fits).
Before retrieval the [CAOM](https://mast.stsci.edu/api/v0/_services.html)
inventory gave obsid 27720066 and 120 s cadence. The archive HEAD response
gave 1,834,560 bytes and the recorded ETag. The host is disjoint from the
[original controls](../src/exoseeker/controls.json), [pilot](../config/pilot.json)
and concurrent TOI-270 study. No additional sectors or targets, no pixel
files or alternative apertures, no worker or discovery queue. Use the SPOC
aperture, one thread, an 8 MB transfer ceiling and a 60 s CPU budget.

## Fixed search and scoring

* Verify product identity, FITS checksums, time system and units using
  [the existing reader](../src/exoseeker/science.py). Keep QUALITY zero,
  finite time, flux and error with positive error. Process PDCSAP and SAP
  separately. The latter is a sensitivity check on shared detector pixels.
  Do not clip samples, fill gaps or apply the shorter periodic detrend.
* Test centers every 10 minutes from the first surviving cadence to the
  last and widths D from 3 to 36 h in one-hour steps. Use half-open bins.
  For each box ±0.5 D use two flanks at absolute distances 0.75–1.25 D.
  Require 70% of nominal two-minute coverage in each of these three bins
  and 50% in each third of the central box.
* Estimate flux and time in each bin by inverse variance weighting.
  Interpolate the two flank means linearly to the mean in-box time. If
  u is the interpolation fraction, estimate loss L as interpolated flux
  minus mean in-box flux. Take relative depth L divided by positive
  interpolated flux. Score L divided by the square root of
  1/Wbox + (1−u)²/Wleft + u²/Wright, with W the total inverse variance.
  This formal white-noise score omits correlations and trial multiplicity.
* Accept positive dips scoring at least 10. Greedily remove overlapping
  central boxes from lower ranks. Break ties by earlier center then
  shorter duration. Record all retained peaks. At the strongest PDCSAP
  event recompute depth after omitting successive one-hour blocks from
  the full ±1.25 D window. Report the range over finite fits with all
  three means available. This is a sensitivity diagnostic only.
* Score the top PDCSAP event against the frozen reference, and separately
  report any lower-ranked match and the SAP outcome. Do not change the
  cut, rescue a miss or estimate reliability from this one control.

## Conditional recurrence test

Use only the leading PDCSAP event. Keep its time and width fixed.
Evaluate periods from max(2 days, 2.5 D) through 40 days, rounded up
to the first integer 10-minute step and sampled every 10 minutes.
This avoids overlap of neighboring full fitting windows. At all other
integer cycles within the sampled time span use the same support rule,
score cut and width. Require a relative depth between 0.5 and 1.5 times
the leading depth. Tabulate periods with no testable repeat, at least one
testable repeat failing this criterion, or all testable repeats meeting it.
Keep contiguous ranges of grid values and mixed outcomes. Only under
strict periodicity, similar depths and perfect detectability in supported
windows does a failed repeat contradict a period. Noise, timing variations,
gaps and grid spacing can defeat that assumption. Harmonic alternatives
with no sampled recurrence remain indistinguishable. No precise period,
posterior, confirmation or discovery can be inferred from one event.
