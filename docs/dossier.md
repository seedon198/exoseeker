# Private rehearsal dossier

Use the Scientific Submission Centre to inspect a completed TESS development
control and download its draft ZIP. Extraction and review are local. All
current targets are known controls. The draft provides no discovery,
confirmation, upload permission or independent verification.

## Reading a draft

1. Extract the outer ZIP into a new private directory. Verify its contents
   before reviewing the science. From that directory, use
   `shasum -a 256 -c SHA256SUMS` on macOS or `sha256sum -c SHA256SUMS` on Linux.
   The eight hashes detect changes relative to this copy of the manifest.
   They cannot authenticate its origin. Keep the original ZIP separately.
2. Open `manuscript.html` with `diagnostics.png` alongside it. The draft
   works offline. Use the browser’s print view for a local PDF of the text
   and figure. `manuscript.md` contains the same sections.
   `diagnostics.pdf` is the stored diagnostic figure alone.
3. Inspect `dossier.json` for the run, observation identifiers, input URLs
   and hashes, software and search settings, measured BLS signal, reference,
   catalog comparison, assessment time, case revision and remaining concerns.
   The assessment fingerprint identifies the science snapshot. The separate
   `evidence_sha256` hashes the exact bytes of the enclosed `evidence.zip`.
4. Open `evidence.zip` separately for the original control report,
   per-stage provenance and source hashes, light curve and periodogram CSVs,
   and available supplements. Its files are unchanged. Recover raw FITS via
   the archived product identifiers and verify their hashes. The archive
   cannot guarantee future access to identical releases.
5. Compare `sampled_events.csv` with the photometry. The times are predicted
   BLS centres in BTJD (BJD TDB minus 2457000). Counts describe samples in
   each box. Only boxes with at least three samples enter this table.
   `windows.csv` gives illustrative start, midpoint and end in **full BJD
   TDB** and cycles relative to the fitted BLS epoch. A header alone means
   projections were withheld. Check the timing assessment for stale
   extrapolations, missing uncertainties or disagreement with the reference.
   Never schedule follow-up from these windows.

## Boundaries

The [methods](scientific_methods.md) describe the original measurements.
Review the [catalog protocol](catalogs.md) before interpreting a match.
A conditional physical fit or an alternative search on the same data cannot
supply independent validation. Check the [ExoFOP guidelines](https://exofop.ipac.caltech.edu/tess/candidate_help.php)
and [August 19, 2026 announcement](https://exofop.ipac.caltech.edu/tess/)
before considering any future publication workflow. Both were consulted on
2026-12-20 UTC. This local format is for rehearsal only.

The server supplies a verified scientific package and a machine-generated
assessment. The exporter checks archive integrity, expected members, control
identity, sector sequence, result and catalog consistency. The draft keeps
the assessment's revision, evidence fingerprint, UTC timestamp, automatic
checks, blockers and numeric windows. Private review decisions, stage,
history, free-text notes and user-entered references stay out. This is
still a private research record. The package includes run identifiers,
source metadata and environment information.

The same evidence, assessment, revision and exporter produce identical
bytes on the tested runtime. A fresh assessment can change the time and
illustrative projections. Save each ZIP needed for exact future comparison.
No archive upload, email or remote account operation runs during export.

## Verification record

On 2026-12-20 UTC, `.venv/bin/python -m pytest -q tests/test_dossier.py`
passed 17 offline cases, including privacy, altered evidence, invalid CSV
inputs and failed catalog checks. The fixtures stayed in memory. Ruff lint
and formatting passed for this module and its tests.

A separate read-only test used the nine control reports and verified
evidence packages served on loopback at 01:14 UTC. With the local assessment
function and revision zero, each pair of exports was byte-identical. All
nine passed ZIP integrity, inner archive equality, SHA-256 verification
and event and projection row counts. Only the two WASP-4 runs produced
illustrative windows. Offline Chrome opened the extracted Sector 28 draft
and figure without horizontal overflow at 320, 390, 768 and 1366 px,
made no outbound page requests and generated an A4 PDF in memory.
This check did not exercise the deployed submission API, other browsers,
scientific eligibility or external submission.
