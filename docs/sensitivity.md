# Longer median window on a completed control

The [sensitivity kernel](../src/exoseeker/sensitivity.py) uses the
1.25-day sample median from the [earlier comparison](detrending.md).
This is one fixed change to the default 0.75-day detrend. Compare the
new peak against the original stored BLS report. Both use the same
photometry and therefore cannot provide independent confirmation.

## Contract

`sensitivity.analyze(manifest, paths)` takes the decoded run manifest
and ordered local paths of the original FITS objects. It does no
scheduling, network access, database work or evidence writes. The
caller supplies a completed report and retains its original comparison.
The kernel accepts the packaged development reference and one or two
ordered consecutive sectors only. It checks TIC-specific product pins,
file size and SHA-256, FITS identity, HDU checksums, units and time
standards. It verifies the input bytes again after reading. Product
URLs are unused. It rejects symlinks, invalid hashes, duplicates and
unsupported sector combinations before running the search.

The procedure applies [the original scientific code](../src/exoseeker/science.py)
with the same quality filtering, PDCSAP errors, per-sector normalization,
gap boundaries, weighted BLS grid, vetting and reference tolerances.
The longer nominal median window corresponds to 901 samples at
two-minute cadence on sufficiently long segments. The code limits
the window for short segments and reflects samples at edges.
Quality cuts and irregular sampling can stretch the actual time span.
No transit masking or trend-uncertainty model was added.

Output has the `science.compare` fields including `signal`, `reference`,
`residuals`, `nearest_period_ratio`, `outcome`, `novelty` and `sample`.
Schema `exoseeker.sensitivity.v1` also contains limitations and
provenance with ordered input identities, TIC, exact settings, source
hashes and dependency versions. It excludes wall times and local file
paths. The compact strict JSON payload is limited to 512,000 bytes.
A size violation or nonfinite JSON value fails the check.

## Development measurements · 2026-12-19 UTC

Nine existing reports on four stars were replayed from a closed,
read-only validation snapshot. No additional observations were acquired.
Columns give the BLS box depth in percent and the relative change
100 × (longer depth / original depth − 1), using full precision.

| Control | Sector | 0.75 d median | 1.25 d median | Relative change |
| --- | --- | ---: | ---: | ---: |
| WASP-18 b | 2 | 1.00738 | 1.00821 | +0.083% |
| WASP-18 b | 2 + 3 | 1.00585 | 1.00579 | −0.007% |
| WASP-18 b | 29 | 1.01017 | 1.00990 | −0.027% |
| WASP-18 b | 29 + 30 | 1.00490 | 1.00482 | −0.008% |
| WASP-4 b | 2 | 2.42092 | 2.43011 | +0.379% |
| WASP-4 b | 28 | 2.38438 | 2.40163 | +0.724% |
| TIC 9054370 | 2 | 2.94408 | 3.00357 | +2.021% |
| TIC 9054370 | 29 | 2.95805 | 2.97641 | +0.621% |
| TIC 8989778 | 2 | 14.56541 | 16.21139 | +11.301% |

The same discrete period maximum, warnings and outcome persisted for
each report. The TIC 9054370 peaks remained half-period aliases with
odd/even differences. TIC 8989778 kept its deep eclipse and strong
half-phase flags despite the larger depth change. The six planet
runs recovered their reference signals. Each paired WASP-18 result
reuses the first sector of its visit. Neither this small, selected
sample nor agreement on the same period grid establishes completeness,
optimal filter width or unbiased depth estimation.

## Reproduce

Point `SNAPSHOT` at a trusted, closed validation copy containing the nine
completed reports, their original FITS files and a checkpointed SQLite
database. The real-data test uses a read-only immutable connection
and refuses nonempty WAL files. Omit the store variable for the
standalone guard tests.

```sh
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
EXOSEEKER_SENSITIVITY_STORE="$SNAPSHOT" .venv/bin/python -m pytest -q tests/test_sensitivity.py
```

Eight checks passed in 25.70 s including all nine real comparisons.
The direct execution produced encoded payloads between 2,347 and
4,034 bytes. These checks cover the analysis kernel. Background
scheduling, persistence and dashboard delivery require separate tests.
