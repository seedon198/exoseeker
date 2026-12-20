# TESS host selection for the primary shape test

The [warning protocol](../experiments/blind/protocol.md) uses 24 catalog
controls. Each contributes one public SPOC 120 s light curve. The
[frozen manifest](../config/blind.json) contains the exact metadata
queries, response digests, source references, data product names, release
identifiers and selection parameters. The [v2 partition](../config/blind_splits.json)
binds the manifest, including its protocol digest, to the 33 prior
[host exclusions](partitions.md).

## Metadata selection

Selection used catalog metadata before obtaining any study photometry.
The first pass considered southern binary hosts only. Several matching
periods had incompatible event times. We broadened the binary frame
to both hemispheres and required agreement of both period and phase.
We also restricted the planet controls to systems with measured masses
to avoid ambiguous high-mass labels. This design favors close-in giant
planets. The controls are new to this project, but the catalogs and
reference papers may share TESS data.

1. Reuse the [previous study](prospective.md) metadata snapshots of
   [TESS-EBs v1.0](https://archive.stsci.edu/hlsp/tess-ebs) (Prša et al.,
   2022, [catalog DOI](https://doi.org/10.17909/t9-9gm4-fx30)) and
   [NASA TOI](https://exoplanetarchive.ipac.caltech.edu/docs/API_TOI_columns.html)
   TFOPWG false positives accessed 2026-12-19 UTC. Keep single-entry
   light-curve-file hosts with signal 1, a period, no prior exclusion and
   exactly one same-TIC FP match within 0.2% in period. The FP query
   covers 0.8–6 d. This gives 30 binary candidates for metadata checks.
   Exclude hosts with a NASA PS entry. Require the TOI midpoint within
   60 min of either phase zero or 0.5 using the EB period. Interpret EB
   bjd0 provisionally as BTJD and the TOI epoch as compatible BJD. This
   timing approximation and possible blends limit the reliability of
   individual labels. These are catalog controls, without independent
   spectroscopic reclassification.
2. Query [NASA Planetary Systems](https://exoplanetarchive.ipac.caltech.edu/docs/API_TD_columns.html)
   on 2026-12-20 UTC for transiting systems south of −10° with TIC,
   DR3 identifier and non-limit BJD-TDB timing solutions over 0.8–6 d.
   Remove previously excluded TICs and all TESS-EBs entries. From sorted
   unique TICs, use Python Random(20261220) to draw 32 without replacement.
   Cross-check all 62 TICs in PS without timing filters. Require exactly
   one named planet on each planet host. In the default PS solution require
   measured mass, no mass limit and 0 < mass < 10 Jupiter masses. The upper
   bound is a study cut. For timing, use the latest eligible update and
   then lexicographically last reference. Mass and timing can come from
   different papers. The manifest links each.
3. Request [MAST CAOM](https://mast.stsci.edu/api/v0/invoke) metadata for
   the 62 named hosts on 2026-12-20 UTC. One complete page returned 711
   records. Choose the earliest public two-minute SPOC sector in 1–39
   per host, with observation ID then filename as tie breakers. The EB
   catalog must also list that sector. Of 21 eligible planets retain the
   first 12 in random draw order. Of 18 eligible binary controls sorted
   by TIC draw 12 via Random(20261221). Check separation of at least
   120 arcseconds between catalog positions within this study. Sky
   selection and sector distribution differ between classes. The check
   cannot exclude nearby contaminants or establish aperture identity.
4. Starting from ascending TICs within class, draw four calibration
   hosts each with Random(20261222), binary first then planet. Retain the
   other eight per class for evaluation. No development hosts. Reject
   duplicate TIC, Gaia DR3 or normalized alias against the prior ledger
   where identifiers are supplied. The EB controls lack Gaia identifiers.
   The alias check cannot prove independence for unlisted identifiers.
   Source, outcome and temporal blinding are limited to the documented
   code and Git chronology. Nothing conceals catalog labels from people
   with file access.

## Acquisition and replay

The [selection](../experiments/blind/cohort.py) and host split were
committed in e50ac1f. The [serial retriever](../experiments/blind/inputs.py)
uses the public STScI S3 layout and checks identity, FITS headers, HDU
checksums, time convention and cadence. Permit 2.5 MiB per file, 60 MiB
total and at least 1 GiB free. Reuse verified files. Stop on a failed
product and retry the same command. Never replace or drop a target.

The eight [calibration file digests](../config/blind_calibration_pins.json)
were committed in df72f7f before scoring. The [cutoff](../config/warning_cutoff.json)
was committed in 8f1f445 before evaluation download. Each evaluation
acquisition checks that the stored calibration decision agrees with
the committed cutoff. Use the existing digests for reproduction. The
original one-time freeze option is unnecessary.

The sixteen [evaluation file digests](../config/blind_pins.json) were
committed at 64a3c69 before scoring. The original calibration FITS files
totaled 15,543,360 bytes and evaluation files 30,490,560 bytes. The
combined 46,033,920 bytes fit within the 62,914,560-byte FITS budget.
The [vetting assessment](blind_vetting.md) records outcomes separately.

From the project root, use the locked environment. These commands reuse
or retrieve the exact 24 inputs and keep all evidence outside the worker.

```sh
export PYTHONPATH=src
.venv/bin/python -m experiments.blind.inputs calibration
.venv/bin/python -m experiments.blind.evaluate calibration
.venv/bin/python -m experiments.blind.inputs evaluation
.venv/bin/python -m experiments.blind.evaluate evaluation
```

A changed calibration result or incompatible environment blocks a
fresh evaluation. Preserve the original checkout and local data. The
timestamps on a new run will differ. Replaying selection itself requires
the local snapshots under `results/blind`. Retain `eb.csv`, `fp.csv`,
`ps.csv`, `ps-check.csv` and `mass.csv`, each with its `.url` sidecar,
plus `visits-query.json` and `visits.json`. A later catalog query can
return different data. The manifests and split remain in Git.

```sh
EXOSEEKER_BLIND=results/blind PYTHONPATH=src .venv/bin/python -m pytest -q -rs tests/test_blind_cohort.py tests/test_partitions.py
```

On 2026-12-20 UTC this command passed 36 tests in 1.53 s with no skips.
The [cohort tests](../tests/test_blind_cohort.py) reproduced the frozen
manifest byte for byte from catalog snapshots, verified every pinned
FITS product and exercised the held-out access checks, reuse, missing
pins, disk reserve and exclusion history. An early metadata extraction
attempt encountered empty period fields in TESS-EBs. Selection now
excludes missing periods before conversion. No light curves were accessed
before the split freeze.

## Post hoc review of unmatched evaluation hosts · 2026-12-20 UTC

This inspection followed the evaluation. All four misses remain in both
arms. No further period search, tuning or reclassification occurred.
I verified the [held-out FITS digests](../config/blind_pins.json) and
measurement hashes against `results/blind/report.json` (SHA-256
`ea3fc6cc84addb647f9bd99932c393c74f4800830be046cdbf75d44aaee111ee`).
Recomputing [the frozen matching rule](../experiments/prospective/methods.py)
from each existing event list reproduced its stored verdict and residuals.

Every case had at least three sampled boxes. All four failed **both**
period and timing tests. The nearest permitted ratio r minimizes
|P / (r × P₀) − 1| with reference P₀ and fitted P. Each endpoint is the
signed offset from the nearest allowed phase at the first or last sampled
box. Planets require the fundamental and ±20 min. Binary controls permit
r in {0.5, 1, 2} and ±60 min at either eclipse phase. A nearest ratio
does not imply a genuine alias.

| Host and sector | P₀ (d) | P (d) | Boxes | r | Period error at r | First / last offset (min) |
|---|---:|---:|---:|---:|---:|---:|
| OGLE-TR-10 b · 39 | 3.101278 | 0.624875 | 42 | 1 | −79.851% | +762.2 / +161.7 |
| OGLE-TR-56 b · 39 | 1.211911 | 7.026769 | 3 | 1 | +479.809% | −423.1 / +265.0 |
| TOI-1421.01 · 16 | 2.887857 | 0.517323 | 41 | 0.5 | −64.173% | +967.6 / −857.3 |
| TOI-1555.01 · 15 | 2.099886 | 2.117844 | 12 | 1 | +0.855% | +152.1 / +436.5 |

The following are measurements from the pinned products. The
`LIGHTCURVE` headers define CROWDSAP as the estimated fraction of
aperture light from the target and FLFRCSAP as the fraction of target
light inside the aperture. Values refer to the original aperture.
Applying those fractions directly to the corrected PDCSAP measurements
would risk double correction. The last two columns use the existing
[science.raw](../src/exoseeker/science.py) cadence mask. The error ratio
is median(PDCSAP_FLUX_ERR) / median(PDCSAP_FLUX) before local detrending.
It describes the typical formal error relative to the flux level and
does not measure transit significance.

| Host | CROWDSAP | FLFRCSAP | Error ratio | PDCSAP ≤ 0 / retained |
|---|---:|---:|---:|---:|
| OGLE-TR-10 b | 1.678% | 57.685% | 18.53% | 0 / 18,308 |
| OGLE-TR-56 b | 0.716% | 73.702% | 60.67% | 1,002 / 18,412 |
| TOI-1421.01 | 95.178% | 81.569% | 0.142% | 0 / 14,946 |
| TOI-1555.01 | 88.932% | 91.333% | 0.111% | 0 / 17,383 |

* Both OGLE light curves came from Sector 39, camera 1, CCD 3, data
  release 56. The small modeled target fractions and large formal errors
  make contamination and low signal quality plausible concerns. The
  OGLE-TR-10 b peak is about 0.20149 times the catalog period. A numerical
  resemblance to one fifth cannot establish the identity of this peak.
* For OGLE-TR-56 b, the 111.53% fitted box depth cannot describe an
  ordinary fractional loss of positive source light. Within half the
  recorded width on each side of the three measured centers, 6/51, 4/50
  and 46/51 retained fluxes were nonpositive, respectively. In the last
  window at BTJD 2389.17325 the median was −41.19 electrons per second.
  Only two events supported the shape statistic. The warning at this
  unrelated period cannot count as a planet or a binary match.
* The TOI-1421.01 peak has a 5 h box within a 12.42 h period. Its
  shoulders fail the protocol's overlap rule. TOI-1555.01 has the nearest
  relative period of the four misses but exceeds 0.2% and shows a 284.5 min
  growth in the signed endpoint offset. Both binary peaks already had
  odd/even warnings, yet neither matched the labeled signal.

These checks identify the failed conditions. They cannot determine
whether a specific contaminant, spacecraft effect, noise, stellar
variability or a reference mismatch produced a given peak. The two
shared-detector OGLE examples cannot establish a general crowding
threshold. Test any future quality warning on new hosts.

## Repeatable photometry checks on the original cohort

```sh
.venv/bin/python -m experiments.blind.photometry --folder results/blind
```

The [offline diagnostic](../experiments/blind/photometry.py) verifies
the study, reopens the original products and applies the worker's
quality, finite-value and positive-uncertainty filters. It counts
nonpositive PDCSAP samples and computes the median in each sampled
window using the original centers and widths. It also checks that the
window counts agree with the search. An empty window provides no median.
Box depths outside (0,100] percent are incompatible with interpreting the
fit as a fractional loss at a unit baseline. No clipping or reanalysis
takes place. A nonpositive median warns about the photometry. It cannot
identify the physical source. See the [aperture discussion](pixels.md)
for the limits of the modeled CROWDSAP fraction.

This is a post hoc check. The half-flux mark is a description of the
modeled aperture, with no measured rejection rate. Three of 24 targets
had modeled fractions below one half. They were TOI-368.01 (0.38039),
OGLE-TR-10 b (0.01678) and OGLE-TR-56 b (0.00716). Only OGLE-TR-56 b
had a fitted depth outside the specified range and a sampled window with
a nonpositive median. The third window contained 46 nonpositive samples
among 51. All 24 outcomes remain in the frozen study. This check runs
separately from the deployed detector.
