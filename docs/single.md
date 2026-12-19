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

## Result · 2026-12-19 UTC

**The published transit was the highest ranked dip.** Both flux series
selected 2458830.76426837 BJD TDB, 1.34 minutes earlier than the fixed
reference. The residual is smaller than one grid step and does not
measure timing precision. Both returned a width of 22 h, shorter than
the published first-to-fourth-contact duration by 2.096 h (8.70%).
A rectangular box cannot characterize ingress, egress or limb darkening.
Each flux series had 330, 654 and 323 retained cadences in the selected
left flank, box and right flank.

| Quantity | PDCSAP | SAP |
| --- | ---: | ---: |
| Quality-selected cadences / original | 16,518 / 18,052 | 16,518 / 18,052 |
| Supported boxes / tested | 96,184 / 121,414 | 96,184 / 121,414 |
| Overlapping boxes reaching the cut | 8,562 | 7,074 |
| Retained distinct local maxima | 6 | 6 |
| Ranks matching the reference | 1 | 1 |
| Top relative box depth (%) | 0.41145 | 0.41447 |
| Top formal score | 158.25 | 160.36 |
| Second formal score | 20.87 | 16.28 |

All 55 one-hour block omissions gave finite estimates, spanning
0.40892–0.41551% for PDCSAP. Shared systematics, correlated noise,
unresolved blends, baseline changes and gaps can affect both flux series.
Each returned five additional triggers. Their causes are unknown. The
single external event was recovered and no other event had a frozen
positive label. Neither an astrophysical classification nor a measured
false-positive rate follows from these extra triggers.

The selected timestamps covered 24.7983 d with a largest inter-sample
gap of 1.46665 d. Of 5,431 period-grid values, 1,637 (2.29167–13.65278 d)
had at least one supported repeat and no supported repeat meeting the
score and relative-depth requirements. The other 3,794 (13.65972–40 d)
had no supported repeats. This test cannot distinguish a 15 d trial
period from its 30 d multiple. Shorter periods below the first grid point
and periods above 40 d were outside the test. The conditional set does
not bound the true period without the stated assumptions.

## Reproduction and provenance

Use the locked installation and the commands below from the checkout.
Only acquisition has network access by design. An existing file matching
the pin is reused. Keep the generated `results/single` directory in an
independent archive with this revision. It is isolated from the science
database and the worker's automatic backups.

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
.venv/bin/python -m experiments.single.acquire
.venv/bin/python -m experiments.single.search
.venv/bin/python -m experiments.single.score
.venv/bin/python -m experiments.single.report
EXOSEEKER_TEST_DATA=data .venv/bin/python -m pytest -q tests/test_single.py -rs
```

1. Commit `032527e` fixed target, eligibility, filters, score, recurrence
   rule and reference before the photometry transfer. [Acquisition](../experiments/single/acquire.py)
   downloaded exactly 1,834,560 bytes at 18:22:30 UTC. The single-part
   ETag matched the object MD5. Commit `d596c25` pinned the SHA-256
   `c104ba8140e502711f6cce35a4832045609283d88498fe137e89f0ea5786b8ad`
   before searching. Checksums protect against accidental corruption.
   FITS identity, padded HDU checks and metadata verification passed.
   The file reports release 73, producer spoc-5.0.96-20230729, camera 4,
   CCD 4. An archive reprocessing can prevent retrieving the same bytes.
2. Commit `f7886bf` fixed the [blind scan](../experiments/single/search.py)
   and [scorer](../experiments/single/score.py) before execution. Each
   writes a separate content-verified JSON. On macOS arm64, Python 3.12.13,
   NumPy 2.5.5, SciPy 1.18.1 and Astropy 8.0.3, the detector process took
   0.45 s wall time and reported a maximum resident set of 92,487,680 bytes.
   The complete blind result file SHA-256 was
   `469f6ad19ab166430d7a79b549868652a4658f2c4a09ac3e5be913f2ebe83659`.
   The score file SHA-256 was
   `c00f8b60da9a6aab575bb8133768c75afa459f0a425796731071ce13f301ccd8`.
3. The [visual report](../experiments/single/report.py) exports all twelve
   retained peaks as CSV, a three-panel PNG and an export manifest. The
   local artifacts are `events-8603c30790846288.csv` and
   `diagnostic-8603c30790846288.png`. The close-up shows observed flux
   relative to the interpolated flank line. Twenty-minute means are
   displayed only after scoring. The chart was inspected visually.
4. All eight [targeted tests](../tests/test_single.py) passed with the
   real-data case enabled. The offline replay reproduced every PDCSAP
   and SAP detector output exactly. The first fixture-only run passed
   seven tests and skipped the absent real control result.

This test addresses one long, deep single event on a selected target.
Further evaluation needs independent hosts with shorter and shallower
events, injections across gap and boundary geometries, variable stars,
binary impostors and instrumental controls. Keep this host in development.
No calibrated significance, new candidate or survey performance is claimed.
