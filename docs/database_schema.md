# Store and checkpoint contract

Schema 1 is [schema.sql](../src/exoseeker/schema.sql), schema 2 is
[002.sql](../src/exoseeker/002.sql). Subsequent migrations add
[reviews and catalog checks](../src/exoseeker/003.sql), [diagnostics](../src/exoseeker/004.sql)
and [raw source assets](../src/exoseeker/005.sql). Migrations run under immediate write
transactions with SQLite user_version. Newer unknown schemas fail closed.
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
versions and eligibility sets, search detections, benchmark splits, catalog
snapshots and associations. Keep stable candidate IDs separate from detection
IDs. Use immutable evidence links, timestamped review and note events,
audited many-to-many merge/split records and a separate publication gate.
Do not infer these entities from control reports. Database backups currently
have event history and per-snapshot manifests.
