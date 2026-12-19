# Catalog checks on validation runs

Run `.venv/bin/exoseeker catalogs` after installation and validation. This
performs anonymous, read-only queries for completed control runs, with no
new light curves, searches or edits to the measured results. No runs means
no requests. A source failure returns a nonzero CLI exit and a dated
**Incomplete verification** assessment. Other sources and older checks stay
available. Novelty remains **not established** for every outcome.

## Live check on 2026-12-19 UTC

A first pass against a temporary SQLite backup of the five completed reports
took 19.3 s on this host. The five archive responses parsed successfully.
Data access and documentation checks below are dated 2026-12-19 UTC.
The counts in the last three rows describe the public release tables, of
which only rows with a selected host identifier are retained.

| Source | Input and version | Response rows | Rows for four TICs |
| --- | --- | ---: | ---: |
| [NASA Exoplanet Archive PS](https://exoplanetarchive.ipac.caltech.edu/docs/API_TD_columns.html) | [TAP](https://exoplanetarchive.ipac.caltech.edu/docs/TAP/usingTAP.html) reference-specific rows including non-default solutions, retrieval date and rowupdate | 41 | 41 |
| [NASA TOI](https://exoplanetarchive.ipac.caltech.edu/docs/API_TOI_columns.html) | TAP dispositions including KP, CP, PC, FP and FA, retrieval date and rowupdate | 2 | 2 |
| [TESS-EBs](https://archive.stsci.edu/hlsp/tess-ebs) | [MAST v1.0](https://archive.stsci.edu/hlsps/tess-ebs/hlsp_tess-ebs_tess_lcf-ffi_s0001-s0026_tess_v1.0_cat.csv), Prša et al. 2022 | 4,584 | 3 |
| [ExoFOP community candidates](https://exofop.ipac.caltech.edu/tess/Introduction_to_ExoFOP_php_functions.php) | [CTOI snapshot](https://exofop.ipac.caltech.edu/tess/json/ctois.csv), last modified 2026-12-19 00:05:44 GMT | 5,139 | 0 |
| [DIAmante](https://archive.stsci.edu/hlsp/diamante) | [MAST v2](https://archive.stsci.edu/hlsps/diamante/hlsp_diamante_tess_lightcurve_catalog_tess_v2_cat.csv), 2022 release | 1,160 | 0 |

**A known planet also appears in the eclipsing binary table.** TIC
100100827 (WASP-18) has an entry in TESS-EBs v1.0, signal 1, with period
0.9414549156684436 d and bjd0 1355.4059419738815. The fitted windows
overlap both this ephemeris and the NASA PS and TOI 185.01 ephemerides.
The interface surfaces **Conflicting catalog labels** on both runs. A
catalog membership veto would discard a positive control. Neither that
listing nor these period matches distinguish the physical source of the dip.

| Development run | Same-TIC comparisons | Windows with overlap / sampled |
| --- | --- | ---: |
| WASP-18 b, sector 2 | PS, TOI 185.01 KP, TESS-EBs signal 1 | 28 / 28 for each |
| WASP-18 b, sectors 2 and 3 | Same three labels | 48 / 48 for each |
| WASP-4 b, sector 2 | PS and TOI 232.01 KP | 18 / 18 for each |
| TIC 9054370, sector 2 | TESS-EBs signal 1 at half the catalog period | 16 / 16 |
| TIC 8989778, sector 2 | TESS-EBs signal 1 at the catalog period | 43 / 43 |

These are comparisons of predicted windows sampled by the pipeline. The
overlap fractions are not detection rates. No match in CTOI or DIAmante
says nothing about coverage or priority. The PS and TOI tables, the pinned
reference solutions and light-curve-derived catalogs can share observations.

## Reproducible comparison rule, revision 1

1. Restrict to exact TIC keys from the control manifest. Match all returned
   PS references and preserve the names and dispositions of individual
   systems. Ignore limited (non-measurement) PS and TOI periods and epochs.
   PS epochs require an explicit BJD-TDB scale. TOI and CTOI specify BJD
   without a scale here. Their comparisons are provisional. Following the
   [control protocol](scientific_methods.md), TESS-EB bjd0 is provisionally
   interpreted as BTJD. The [DIAmante definitions](https://archive.stsci.edu/hlsps/diamante/hlsp_diamante_tess_lightcurve_all_tess_v2_readme-catalog.txt)
   give t0Lin and t0Fit in BTJD. Use periodLin with t0Lin and periodBLS
   with t0Fit. Convert BTJD to full BJD by adding 2,457,000.
2. Consider recovered/catalog period ratios 0.5, 1 and 2. Require a fractional
   deviation from the selected harmonic of at most 0.002, carried over from
   the development controls. Unknown periods remain unknown.
3. Compare each measured run's sampled box center with the nearest predicted
   catalog event. For TESS-EBs also allow the opposite orbital phase, an
   approximation that can fail for eccentric binaries. Define geometric
   overlap by an absolute offset no greater than half the sum of the two
   durations. If a catalog duration is missing, substitute the measured
   duration. A missing epoch or a tolerance of at least one quarter of a
   catalog orbit precludes a timing match.
4. Where both uncertainties exist, project the catalog epoch error as
   sqrt(σ₀² + n²σₚ²) for nearest cycle n. Take the larger absolute value
   of asymmetric errors. A projected error larger than the overlap tolerance
   at any window marks timing uncertain. Missing errors are exposed as null.
   This diagnostic omits period-epoch covariance, detector fit uncertainty
   and timing variations. It is not a joint confidence interval.
5. Provisional overlap needs at least three windows and 80% of all sampled
   windows. Display one representative per source, name and disposition,
   preferring overlap then event count, smallest period deviation and a
   stable record hash as final tiebreaker. Preserve all projected rows in
   SQLite. These are development heuristics with no calibration. Other
   aliases, missing data or period changes can break true associations.
   Conflicting positive and impostor labels call for human review.

## Storage and limits

* `catalog_snapshots` appends a record for each attempted source. Success
  records carry the exact URL, selected keys, UTC Unix retrieval time, projected
  fields, row counts, response SHA-256, normalized record digest, code digest,
  validators where supplied and the input values used. These are reproducible
  extracts. Unrelated rows and the full raw source files are not archived.
  Failed attempts store the intended URL and a bounded error. IDs are opaque.
* `catalog_checks` appends a summary per completed report referencing all five
  snapshot IDs and the matching rules. The dashboard reads the latest one.
  Older control ZIPs retain their original reference comparison. The newer
  checks are separate operational records included in SQLite backups.
* The client allows one HTTPS request at a time, spaces requests by at least
  one second, disables redirects and ambient credentials, caps each body at
  4 MiB and stops starting requests after 50 s. TAP asks for 501 rows and
  treats more than 500 as incomplete. Static releases are read conditionally
  with an ETag when possible. A 304 requires the prior projected record hash
  to match. The versioned TESS-EBs and DIAmante URLs have pinned checksums.
  Review changed bytes explicitly. No source is retried inside the batch.
* Six offline tests passed on 2026-12-19 using the locked environment with
  `.venv/bin/python -m pytest tests/test_catalogs.py -q`. They cover phase,
  period and harmonic checks, time scales, limits, uncertainty, units,
  malformed input, a simulated outage, conditional fetch and retained history.
* [Coverage gaps](../research/catalog_coverage.md) remain. This workflow
  does not resolve alternate TIC identities, neighbor contamination, pixel
  localization, all false-positive and independent surveys, or literature.
  Validate rule thresholds on host-separated controls before any use in
  automated scientific decisions.
