# Architecture

One [local store](database_schema.md) serves separate worker and dashboard
processes. SQLite in WAL mode holds job state, evidence links, reviews and
verified experiment progress. Content-addressed files hold FITS products,
scientific arrays, reports and archived study files. The [services](services.md)
on this Mac use launchd. Closing the dashboard does not stop processing.
The core worker uses a small [validation manifest](../src/exoseeker/controls.json)
and [later-visit pins](../src/exoseeker/returns.json). The versioned
campaign manager rejects discovery mode and unknown targets.

    versioned product → download → FITS validation → sector preprocessing
                                                        ↓
               ordered set of sector outputs → combine → BLS → vet
                                                               ↓
                         reference snapshot → compare → evidence

A transaction schedules idempotent stage jobs with explicit dependencies.
Workers claim only ready jobs, renew a short lease, verify inputs, compute
outside transactions, atomically publish and verify bytes, then commit only
if still owning the lease. A restart checks stored hashes and recovers expired
claims. Bound repeated work to one stage per active job. Analysis scope is
a set of product versions, never a permanent flag on a star. New sectors
reuse upstream checkpoints. Reference changes enter downstream of the search.

## Reconciliation and monitoring

The continuous worker checks the [paged inventory](inventory.md) for
active validation hosts. It keeps the original single-page poller for
other hosts in the legacy control list. The campaign scheduler requires
a complete, fresh snapshot, a matching release, an active plan and
[resource headroom](budgets.md). Admission and its dependency graph
commit in one transaction. A later visit reuses unchanged products and
sector checkpoints. Failed scans preserve the previous published snapshot.
One scheduler runs per store. The first turn favors more planned sectors,
then smaller transfers. Subsequent turns favor the least recently served
eligible target. This heuristic has no calibrated detection utility.

The [worker](../src/exoseeker/worker.py) holds an OS lock per local store.
It checks pause and resource limits between stages. With the continuous
worker, [health telemetry](../src/exoseeker/monitor.py) records at most one
sample per two-minute UTC slot for 14 days. The 48-hour summary exposes
gaps. Integrity audits run at startup and then every six hours while
resources and pause state permit. [Snapshots](recovery.md) include
committed experiment data and the object set of the SQLite snapshot.

## Review and experimental evidence

The worker also computes event sampling and relative centroid motion as
a separate descendant of the search and original products. Catalog checks
run when due on idle cycles, independently of scientific stage identities.
The dashboard has no job executor. It accepts append-only notes and
dispositions, reasoned group edits, worker and calibration pause and
resume requests, campaign lifecycle changes and worker requests for
backups, catalog checks and alternate detrending. A requested sensitivity
stage depends on the existing report and raw files. It contributes only a
verified supplement. Reconciliation never promotes a study to a signal.
Loopback, host and same-origin checks restrict browser
access. Local processes on the machine are trusted.

TLS, Gaia, physical fits and pixel diagnostics have independent reproduction
commands. Imported records link by exact inputs. The original report is
immutable. An export derives a new ZIP with a supplement and base hash.
Review notes stay in the private store. Backups contain the private store.

The [signal index](associations.md) runs at worker startup, after a
completed report and on TLS import. Measurement fingerprints let identical
measurements on the same inputs share multiple origins. Grouping requires
compatible same-host events across the observed baseline. Ambiguous
associations and harmonics remain separate for review. Merges and splits
use a revision check and preserve prior assignments. A group represents
agreement about a measured dip. It confers no candidate status.

## Study isolation

The [importer](../src/exoseeker/validation.py) archives completed
[pilot](benchmark_pilot.md), [paired](paired_trials.md), [multiple-planet](multi.md)
and [single-event](single.md) studies separately. The four development
hosts in the main job graph retain their original counts. Each study has
its own input and output manifest, report and ZIP export. Synthetic
results cannot enter the signal index through this importer.

With explicit configuration the worker supervises a single lower-priority
[calibration process](../src/exoseeker/experiment.py). This offline child
executes the trusted checkout with a restricted environment, one numerical
thread and a separate writer lock. It reads three existing light curves
for two development hosts. The [design](calibration.md) fixes 1,998
calibration pairs, 2,000 evaluation pairs and 640 injection pairs. Each
pair compares masking and subtraction. The child freezes thresholds before
evaluation and records a baseline before the first injection.

The child publishes each immutable checkpoint before advancing its
summary. A supervisor poll verifies and commits the new prefix of ordered
pairs to [SQLite](calibration_store.md). Dashboard counts and backups use
that committed prefix. The working files can be ahead of the database
between polls. The runner checks them on restart and rejects recipe
changes. The supervisor applies bounded retries and quarantine, and can
reconstruct missing acknowledged files from the store. An interrupted
pair may need repeating along with in-memory preparation.

## Local submission review

The [submission API](../src/exoseeker/submission_api.py) projects one
completed control from the same rows as the dashboard. Within one SQLite
snapshot it verifies the original ZIP, linked evidence and latest catalog
check, then binds the scientific projection and the SHA-256 of the
supplemented ZIP into one evidence identifier. Private human text stays
outside that identifier. Pending sensitivity requests can change the
projection before new results arrive.

The server computes the [checklist](submission_checks.md) locally. The
case index only exposes stages, run IDs, revisions and last edit times.
The selected report also returns the full private history. Writes require
a same-origin POST, current revision and matching evidence ID in one
immediate transaction. Exports recheck both and accept a review timestamp
at most 24 hours old. A changed case returns HTTP 409. Integrity failure
blocks release of the draft. The export path has no journal writes, queue
changes, outreach or publication steps. It omits the index and personal
review fields. The [draft](dossier.md) is produced in memory for these
bounded inputs. Reassess memory, latency and write contention before any
larger population.

## Remaining production boundary

A broader search requires scientific validation, acceptance tests and
owner approval of the feasibility report and a versioned campaign. Future
work includes atomic cursor and release updates, reconciliation of older
pages, priority and age scheduling under resource budgets, shorter search
checkpoints for longer baselines and independent candidate verification.
Preserve measured evidence, separate human review from acquisition and
keep validation results outside any discovery queue.
