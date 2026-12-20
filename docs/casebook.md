# Case history in the Scientific Submission Centre

Each completed report from a pinned TESS development control has its own
private case history. A second sector combination gets a separate history
even if it covers the same star. Existing review actions, report artifacts
and worker jobs remain independent. Opening a report starts at revision
zero with the label **Detected** and an empty history.

Save a reason of up to 2,000 characters with each entry. A citation or
other reference of up to 400 characters is optional. Both fields are
plain text. No reference is fetched. Keep secrets out of these fields.
Private notes persist in SQLite and travel with backups.

Choose any of `detected`, `investigating`, `novelty_review`, `internal_review`,
`drafting`, `inconclusive` or `false_positive`. Record a correction or reopen a
case by adding another entry. Earlier reasons stay visible. These are local
judgments about a control. They carry no external status, establish no
novelty, and cannot trigger a submission or a discovery campaign.

## Storage and recovery

The first valid save creates the [version 1 tables and triggers](../src/exoseeker/casebook_v1.sql)
inside the same SQLite write transaction as the entry. Reading an old
snapshot requires no new table. The store stays at schema 13. The
[casebook module](../src/exoseeker/casebook.py) checks the completed report,
its development manifest and pinned inputs. The API supplies the verified
evidence identifier. The digest records what the reviewer saw. Reconstructing
old evidence still requires the corresponding source data and software.

Writes require the revision read by the reviewer. If another tab saved
first, reload and read its entry before recording a decision. Each revision
stores a UTC Unix timestamp and the evidence identifier in effect at save
time. Revision order survives wall clock changes. An old judgment remains
linked to the original evidence when a new catalog check arrives.

SQLite triggers prohibit updates, deletion, replacement and skipped revisions.
Each SHA-256 digest covers a version tag, run identifier, previous digest and
all fields of the entry as canonical JSON. A separate head records the last
revision and digest. Reads and integrity checks verify the chain. A damaged
report awaiting repair retains its history but cannot receive new entries.
Use a [verified independent backup](recovery.md) for damaged history. A
local digest chain cannot authenticate the author or detect a deliberate
rewrite of the entire database. Older installed workers can copy these
tables in a SQLite snapshot but lack case-specific verification. Use a
release with casebook support to verify the copy.

## Checks on 2026-12-20 UTC

The 22 focused tests in `tests/test_casebook.py` passed, including rollback
of the first write, competing tabs, invalid external stages, reversals,
history corruption and backup recovery. An additional private restore of
`20261220T005201Z-fcc5f5f7` exercised all nine control reports. The initial
test omitted a read transaction during evidence export and correctly failed
the snapshot guard. With a consistent read transaction, all nine test
entries and evidence identifiers survived a further backup and restore.
The counts stayed at 82 jobs, 83 attempts, nine reports and zero review
rows. A deliberately changed case head on the disposable copy triggered a
verification issue and blocked a new backup. The live store was untouched.
