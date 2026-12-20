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
