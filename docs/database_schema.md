# Store and checkpoint contract

Schema 1 is [schema.sql](../src/exoseeker/schema.sql), schema 2 is
[002.sql](../src/exoseeker/002.sql). Subsequent migrations add
[reviews and catalog checks](../src/exoseeker/003.sql), [diagnostics](../src/exoseeker/004.sql)
and [raw source assets](../src/exoseeker/005.sql). Schemas 6 through 9
cover signal association, health, archived studies and calibration below.
[Store initialization](../src/exoseeker/store.py) applies each migration
in its own immediate write transaction with SQLite `user_version`.
Newer unknown schemas fail closed. Back up before upgrading.
Foreign keys are enabled per connection. WAL with synchronous FULL and
short write transactions supports concurrent local reads.

| Relation | Identity and meaning |
| --- | --- |
| jobs | SHA-256 of canonical JSON containing TIC, stage, revision, explicit configuration and ordered parent IDs. A download includes the public filename, URL, sector and expected bytes' SHA-256. State, earliest retry, lease, output digest, size and errors are mutable. |
| dependencies | Unique child and parent pair, ordered by position. Input order is part of the child's identity. |
| attempts | Unique lease token, job, start, end, result, digest, environment, source hashes and errors. An expired attempt becomes abandoned. |
| runs | Report job ID, TIC, development sample, product list and reference snapshot. Each run preserves its manifest. |
| results | Immutable comparison JSON for a comparison job, including the recovered signal, observed window counts, flags, reference and errors. |
| inventory / cursors | Immutable CAOM row sets keyed by TIC and content hash, latest snapshot, last successful check, next due time and error per TIC. |
| reviews | An append-only sequence per run. Notes preserve the prior disposition. SQL triggers block deletion or updates. |
| catalog_snapshots / catalog_checks | Source metadata, access time, selected rows, failures and dated run-level assessments. Each refresh retains its own history. |
| analysis_evidence / evidence_links | SHA-256 of the exact attached JSON bytes, algorithm and import time, linked to one or more runs with the agreement assessment. |
| run_diagnostics | Independent coverage and centroid jobs associated with each original run. |
| source_assets | Full digest, size and public product name for raw pixel data required by attached analyses. |
| events / settings | Timestamped operational history and current pause, heartbeat, backup and worker state. |

## Signal groups · schema 6

[006.sql](../src/exoseeker/006.sql) implements the
[association rule and audit trail](associations.md) for control detections.

| Relation | Identity and meaning |
| --- | --- |
| signal_detections | Measurement fingerprint, TIC, BLS or TLS, combined curve digest and recorded measurement. |
| signal_origins | Each run and source digest points to one detection. Several origins may share an identical detection. |
| signal_pairs | Ordered pair of same-host detection IDs, comparison kind and measured agreement or disagreement. |
| signal_groups | Persistent group ID and TIC. Retired IDs remain traceable. |
| signal_actions | Ordered seed, associate, merge and split events with source, destination, rule, reason and UTC timestamp. |
| signal_membership / signal_current | Each action identifies the affected detections. The view projects the last move per detection. |

Triggers reject updates and deletions of actions and membership rows. A
new membership row must have the latest action, the destination's TIC and
the expected source group. Run-level reviews remain attached to the run.
Preserve this history during migration. Reindexing from scratch in a
different arrival order can assign different group IDs.

## Health and archived studies · schemas 7 and 9

[007.sql](../src/exoseeker/007.sql) adds four tables.

| Relation | Identity and meaning |
| --- | --- |
| observations_health | At most one sample per UTC two-minute slot. Instance, queue counts, state, process RSS, disk space, system CPU, memory and network counters. The worker retains closed window summaries in events and prunes detailed telemetry after 14 days. |
| integrity_runs | Dated checks with issue count and up to 30 issue descriptions. Kept independently of the health sample window. |
| validation_records | SHA-256 of the canonical study manifest, study type, import time, manifest and report JSON. |
| validation_files | Per record and file name, SHA-256 and byte count of the object in the store. Multiple records can reference the same bytes. |

[009.sql](../src/exoseeker/009.sql) extends `pilot` and `paired` with
`multi` and `single`. A transaction copies both tables, replaces the pair
and rebuilds the history index. Existing record IDs, filenames, checksums
and links survive the change. No study is automatically imported. The
[importer](../src/exoseeker/validation.py) checks the two additional
controls against [original file hashes](../src/exoseeker/system_pins.json).
See [import instructions](operations.md#archive-a-completed-study).

## Synthetic calibration · schema 8

[008.sql](../src/exoseeker/008.sql) keeps [calibration progress](calibration_store.md)
separate from scientific jobs, detections and reviews.

| Relation | Identity and meaning |
| --- | --- |
| calibration_heads | Recipe SHA-256, monotonically increasing pair count from 0 to 4,638, current summary digest and summary bytes up to 128 KiB. |
| calibration_files | Immutable bytes and digest per recipe and slot. Slots −4, −3, −2 and −1 hold the recipe, frozen thresholds, baseline and final report. Slots 0 through 4,637 hold indexed pairs. Metadata is limited to 128 KiB per file and pairs to 32 KiB each. |
| calibration_log | Append-only UTC import time, summary digest and ordered prefix digest for each observed recipe and count. A poll can import several pairs at once. |

The mirror verifies the SHA-256 over the concatenated binary trial
digests in index order. One transaction commits files, head and log.
The latest summary can advance only after verification. The mirror allows
up to four recipe heads and 128 MiB total file payload per store.

## Checkpoint contract

Times are UTC Unix seconds apart from scientific times explicitly expressed
as BTJD or BJD TDB. TIC is the control host key. FITS headers are JSON at
the validation checkpoint, light curves and BLS arrays use non-pickled NPZ,
original FITS and reports are byte objects. The digest is the filename.
Do not treat any row as a discovery or as a durable judgment about a host.

The job state and stage are separate. A running search is state running,
stage search. Completed means the output was written, flushed, renamed,
hashed again and committed with a valid lease. A repaired artifact must
match the prior digest. This invariant allows independent repair without
discarding downstream work. A change of scientific inputs belongs in a new
graph. Compare alone consumes the reference snapshot. Package updates are
recorded on attempts and never automatically reschedule history. Current
executors accept stage revision 1 only. New algorithms require an explicit
revision and compatible executor before enqueueing.

## Future normalization

Before opening a candidate queue, migrate to explicit targets and identifier
history with coordinate epochs, product release and checksum history, campaign
versions and eligibility sets, benchmark splits and provenance for
production detections and catalog associations. Keep stable candidate IDs
separate from detection IDs. The development signal groups do not establish
candidate status. Preserve evidence links, reviews and audited merge and
split records. Require a separate publication decision. Database backups
retain event history and per-snapshot manifests.

## Validation campaign and review migrations

* [Schema 10](../src/exoseeker/010.sql) stages checked pages in
  `caom_stage`. Per-TIC cursors hold leases and pagination position.
  A published snapshot references immutable product versions. The
  history table records changed inventories. See [inventory](inventory.md).
* [Schema 11](../src/exoseeker/011.sql) identifies each validation
  campaign by its frozen plan digest and enforces unique name and version.
  Append-only actions determine state and the current revision.
  Targets carry scheduling cursors. Runs tie a target and visit sequence
  to a specific inventory snapshot and report. Job membership includes
  the recursive dependency graph and diagnostic outputs. A job shared by
  two active versions has one scientific identity. Verification checks
  graph membership, selected products, references and visit order.
* [Schema 12](../src/exoseeker/012.sql) preserves study IDs, widens the
  study check and archives the separate [prospective controls](prospective.md).
* [Schema 13](../src/exoseeker/013.sql) extends scheduling restrictions
  to requested sensitivity jobs through a view. Parent zero is the
  original report. Other parents are its ordered raw downloads. The job
  specification includes the manifest, method schema and source hashes.
  A manual catalog request records one coalesced request time in settings.
  The next newer catalog assessment satisfies the request. Always inspect
  individual sources for incomplete checks.

## Private journal extension on schema 13

The first valid local submission journal write installs
[casebook v1](../src/exoseeker/casebook_v1.sql) atomically. It leaves
`user_version` at 13 for the running worker. A read of a historical
snapshot does not install the extension. `casebook_v1` has one append-only
row per run and revision, including the evidence fingerprint, UTC time,
local stage, note, optional reference and chained digest.
`casebook_v1_heads` stores the latest revision and hash per run.
[History validation](casebook.md) is part of the updated store verifier
and backup checks. Earlier software copies these tables in full database
snapshots but cannot interpret or audit them. Retain the updated code
with backups and plan an explicit migration before moving past schema 13.
