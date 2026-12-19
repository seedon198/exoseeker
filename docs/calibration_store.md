# Checkpoint recovery for the synthetic calibration

The [development experiment](calibration.md) writes under
`results/calibration`. Its only approved inputs are the three pinned TESS
products for WASP-18 and WASP-4. [Schema 8](../src/exoseeker/008.sql) gives
these synthetic records their own tables. Neither a trial nor a score
creates a signal, candidate, review or scientific job. The
[mirror](../src/exoseeker/calibration_store.py) has no network client and
does not execute experiments.

## Commit boundary and limits

The supervisor reads the atomically published `summary.json`. If it is
unchanged, the mirror reads no trial files. If it advances, the mirror
uses the previously stored digests and new immutable records to verify
the exact ordered SHA-256 prefix. Files staged beyond that count are left
to the experiment's restart checks. The recipe, design, paired protocol,
three input hashes, per-trial host and seed, phase boundaries, metadata
dependencies and running counts must agree. The frozen thresholds
reference the first 1,998 trials. After 2,000 further evaluation trials
the first injection requires the baseline. Trial 4,638 requires the
completed report with the matching summary. Threshold estimation and
scientific scoring belong to the experiment.

A SQLite transaction adds all newly verified files, advances the current
summary and appends an audit entry. A failed check or interrupted commit
leaves the previous prefix authoritative. Files already committed are
immutable. An earlier or conflicting summary fails closed. The audit
retains each observed count, summary digest, prefix digest and UTC import
time. Several trials may finish between imports. Only the latest summary
bytes per recipe are stored. The immutable checkpoints preserve earlier
measurements. File limits are 32 KiB per trial and 128 KiB per metadata
record, with 128 MiB total file payload and four recipe heads per store.
Allow additional space for SQLite pages, the WAL, working files and backups.

## Recovery

After a process interruption, leave the working directory in place. The
producer checks its own prefix and can use newer complete files that
were staged between mirror polls. If the working directory has been lost,
the supervisor can recreate the latest mirrored files when no summary
is present. Following disk loss, a [verified backup](recovery.md) restores
only the prefix already mirrored at its snapshot time. Unsaved work may
need to be recomputed. Do not infer uninterrupted operation from a
successful restore.

For an independent inspection use an unused destination and a trusted
restored store, for example

```sh
.venv/bin/exoseeker --root /path/to/restored verify
.venv/bin/exoseeker --root /path/to/restored calibration-export /path/to/unused-directory
```

The export verifies the stored prefix, file bytes and audit records,
publishes missing files atomically and writes the summary last. A store
without calibration progress returns null. Existing files in an interrupted
automatic restore must be identical. Stop the producer before inspecting
a conflicting directory. Preserve it and export into a fresh directory
for comparison. Keep the source revision, locked environment and original
observations alongside the backup. Checksums detect accidental corruption.
They cannot establish authorship.

## Local verification · 2026-12-19 UTC

A private copy of the first two actual synthetic checkpoints, recipe
`4a9474f16fe9e2ed99cd15b7d27b76735c0689d07b2bc562c4870d58485c6acf`,
passed mirror verification and online SQLite backup. A fresh restore
and export matched the acknowledged files byte for byte. This check
executed no new calibration trials.

Five [storage tests](../tests/test_calibration_store.py) and four
[supervisor tests](../tests/test_experiment.py) passed together with
one Starlette deprecation warning. A shortened, isolated fixture exercised
the phase boundaries, including final publication. Its first draft froze
before the last calibration record and was correctly rejected. The corrected
fixture also verified no-op reads, uncommitted future records, rollback
after an injected transaction failure, file conflicts, symlinks, size
limits, digest errors and rejection of a corrupted backup. This is
software evidence only. It does not establish calibration results,
full-duration stability or a survey false-positive rate.

## Completed study export

The dashboard requests the final JSON only after the last verified
checkpoint. The [reader](../src/exoseeker/calibration_store.py) audits
the ordered trial hashes and counters and checks the results digest and
cell totals in one read transaction. Missing reports and damaged reports
are refused. Separate tests cover complete and incomplete artificial
fixtures and byte-for-byte HTTP download. A restored 454-pair checkpoint
was also tested directly. These are software checks. See the
[deployment log](implementation_status.md) for actual progress.
