# Architecture

One local store, separate worker and interactive review processes. SQLite in WAL
mode is the state authority. Files hold immutable scientific payloads. The
worker uses a small validation manifest as the source inventory. A future
archive reconciler should feed the same graph after release validation.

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

## Planned production boundary

An inventory cursor per query and release will be advanced in the same
transaction as newly discovered product versions. Reconcile old pages on a
slower cadence. Schedule by campaign priority and age within storage, memory
and archive budgets. Use separate leases for long frequency tiles if needed.
For a changed upstream output require a new input identity before reuse.
Versioned evidence and detections should link many-to-many to stable review
identities via audited decisions. Ambiguous aliases remain separate. Catalog
refresh and human review must not mutate detector outputs or block acquisition.
Keep injected datasets in a separate experiment namespace. Do not promote
any validation result into a discovery queue.

## Implemented reconciliation

The optional continuous worker also checks one complete MAST CAOM page per
manifest host, default daily. It stores a content-keyed inventory, schedules
only exact approved public product names and then advances the cursor. A crash
between scheduling and cursor update may replay the page. Job uniqueness
makes this safe. API failures retain prior results. This limited monitor does
not authorize the broader planned release pipeline.

## Review and experimental evidence

The worker also computes event sampling and relative centroid motion as
a separate descendant of the search and original products. Catalog checks
run when due on idle cycles, independently of scientific stage identities.
A single local worker holds an OS lock. The dashboard has no job executor.
Its writes are limited to append-only notes and dispositions, and the
pause preference. Loopback, host and same-origin checks restrict browser
access. Local processes on the machine are trusted.

TLS, Gaia, physical fits and pixel diagnostics have independent reproduction
commands. Imported records link by exact inputs. The original report is
immutable. An export derives a new ZIP with a supplement and base hash.
Review notes stay in the private store. Backups contain the private store.
