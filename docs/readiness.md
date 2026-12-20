# Read-only release evidence

Run the [auditor](../scripts/readiness.py) from the matching checkout.
Point it at a trusted local store containing `state.sqlite` and `objects/`.
It works offline and needs neither the worker nor the web server.

```sh
PYTHONPATH=src .venv/bin/python scripts/readiness.py --root data
```

It emits one compact JSON object. Exit 0 means the evidence could be
read and the integrity check returned no issues. Scientific criteria can
still fail. Exit 2 indicates a capture, schema, integrity or reading
problem. Retry after writes settle if the database changed during capture.
Check the stored schema and use a trusted backup if failures persist.
No outcome approves a release. The auditor cannot start services,
change thresholds, launch searches, migrate databases or repair data.

## Reading the result

* **Integrity and operation.** The auditor invokes
  [Store.verify](../src/exoseeker/store.py) with repairs disabled and
  uses the same [status](../src/exoseeker/api.py) as the dashboard.
  It withholds scientific summaries if verification reports damage.
  Job counts and archive errors describe the captured state. A backup
  timestamp cannot establish independent storage or successful recovery.
  The version identifies the reader. The stored schema is reported separately.
* **Rolling 48 hours.** At the [monitor's](../src/exoseeker/monitor.py)
  two-minute cadence, a full window contains 1,440 slots. The fraction
  divides observed slots by that fixed target. Missing slots after
  the first retained observation form gap runs, including a possible
  trailing gap. The current slot is pending until sampled or closed.
  Slots before the first observation and any pending slot appear in the
  remainder. With no samples, coverage is zero and gaps cannot be located.
  `last_closed` reports the most recent archived window separately, or
  null if unavailable. The monitor can combine several empty windows.
  A sample cannot establish availability between readings. Review outages,
  restarts, resource limits, integrity alerts and backup history together.
* **Catalog coverage.** Count only completed reports. Require dated
  checks with one successful snapshot each for PS, TOI, TESS-EBs,
  CTOI and DIAmante. Show absent checks separately from partial or
  invalid checks. Report [status conflicts](catalogs.md) and distinct
  affected TICs. An incomplete status may hide additional disagreements.
  Even complete coverage of these five sources leaves literature, source
  identification, catalog freshness and novelty open.
* **Validation.** The development trial count records progress. It cannot
  establish a calibrated survey threshold. The [prospective secondary
  eclipse warning](prospective.md) requires at least one newly warned
  matched binary, no newly warned matched planet and at least one matched
  planet across four evaluation hosts per class. The auditor compares
  those counts against the archived decision. Missing evidence remains
  unavailable. The criterion concerns a warning for review.
* **Manual gates.** The script always lists items it cannot verify.
  Use the [feasibility report](../research/feasibility_report.md) and
  [remaining work](next_steps.md) for owner and scientific review.
  There is no overall launch verdict or override.

## Capture and limitations

The auditor reads a temporary private copy of the database and any WAL,
checks source identity, size, timestamps and byte digests across capture,
and lets SQLite read the committed state in query-only mode. The
shared-memory index is disposable and stays off the source path during
the audit. Concurrent database changes, a rollback journal, missing
objects or unexpected links can prevent a reading. The audit needs
temporary space for the database and WAL. It hashes evidence in place.
Use it on demand. For durable snapshots use the [backup procedure](recovery.md).

## Scratch verification on 2026-12-20 UTC

At 00:00:53 UTC a stopped scratch copy of the return-visit study had
81 completed jobs, four stars, nine observations and zero integrity issues.
Five of nine reports had all five checks. Four had no checks. Two reports
had conflicting labels, both for TIC 100100827. The secondary warning
criterion was unmet with one newly warned binary and one newly warned
planet. All 4,638 development trials were recorded.

The copy held 75 samples and 96 missing slots since its first sample.
There was one trailing gap and no closed 48-hour window. A stopped copy
accumulates gaps as wall time advances. These counts cannot measure the
operating service. Source database identity and timestamps remained
unchanged. All 17 [offline tests](../tests/test_readiness.py) and Ruff
checks passed, including a committed WAL entry, unchanged source files,
a concurrent write, missing evidence, open and closed windows and a
failed scientific criterion. No live deployment was audited here.

## Separate primary-shape study

The standalone 24-target study is optional and stays separate from
worker statistics. From the committed checkout, request its verification
alongside the operational database.

```sh
.venv/bin/python -m scripts.readiness --root data --shape-study results/blind
```

Without that option the primary-shape criterion reads `not requested`.
An explicitly requested missing or changed dataset fails the audit.
The [offline verifier](../experiments/blind/evaluate_audit.py) checks the
original catalog selection, FITS identities, measurements, cutoff and
host-level comparisons. At 01:02 UTC on 2026-12-20 the live audit found
zero integrity issues. The earlier [secondary warning](prospective.md)
still failed its condition. The [primary shape warning](blind_vetting.md)
met a different criterion on different hosts. Five matched binary
controls remained without a warning and four signals were unresolved.
Neither outcome changes the worker's decisions or closes release gates.
