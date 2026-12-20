# Inspecting a 48-hour worker record

Use the [stability report](../scripts/stability.py) from the matching
checkout to review acceptance item 36 alongside [readiness](readiness.md).
It requires the locked Python environment, a trusted local store and space
for a temporary copy of the database and WAL. It runs offline without
starting a worker, changing the database or triggering archive requests.

```sh
PYTHONPATH=src .venv/bin/python -m scripts.stability --root data --backup-dir backups
```

The command prints JSON. Exit 0 means the requested evidence was read
successfully. A fresh store with no samples can return 0. Exit 2 indicates
a capture failure, an integrity problem or inconsistent records. A writer
can change the database during capture. Retry after it settles and investigate
persistent failures with the [recovery guide](recovery.md). Keep the JSON
private. No output approves a release or enables discovery.

## Interpreting the clocks

* The [recorder](../src/exoseeker/monitor.py) samples **between stages**,
  at most once per two-minute UTC slot. A fixed interval has 1,440 slots.
  `next_fixed_end_utc` is the boundary for the recorder's next archive.
  The recorder writes that archive on its first sample at or after the
  boundary. A stopped worker can leave `closure_pending` true.
* `archived` preserves each fixed interval, including records combining
  multiple empty windows after a long outage. Check the `windows` count.
  The report recomputes sampling counts from retained detail when
  `raw_rechecked` is true. Otherwise only the summary and persistent
  audit records remain available for reconciliation. The recorder
  expires detail after 14 days of slot time.
* `trailing` ends at the most recent **closed** slot boundary and covers
  up to 48 hours since the monitor began. The start is inclusive and the
  end exclusive. `samples + missing + before_monitor_start` must equal
  1,440. An unfinished slot can appear in readiness or the dashboard but
  never increases this sample count. Each gap lists its UTC boundaries
  and missing slots. Absence of samples alone cannot identify its cause.
* `clean_sample_streak` is a conservative diagnostic of consecutive
  available slots. Gaps, worker changes, unavailable states, failed jobs,
  expired leases, failed or abandoned attempts, bad integrity checks and
  logged starts, stops, restores, pauses or resumes break the sequence.
  Even an interruption detected during the current unfinished slot can
  reset it. Events between samples can therefore explain a shorter streak
  than the apparent sample count. `earliest_full_streak_end_utc` projects
  a 1,440-slot sequence if every remaining slot qualifies. It is null when
  there are no recent readings. A boundary can pass while the sample
  record still has gaps. This timing diagnostic gives no evidence of
  availability between readings or of operator absence.

## Operational checks

Review `events_through_capture` and `audit_cadence_through_capture`
through the capture time, including the current slot. The latter measures
the largest gap between recorded integrity checks, including time from
the beginning and to the end of the inspected span. Compare this to the
intended six-hour period. `finished_attempts` covers closed slots only.
The latest heartbeat can remain recent briefly after a graceful stop.

Check the following evidence separately even if a full sequence is present.

* **Limits.** Peak CPU and memory are host samples. RSS measures the worker
  alone. `active_limits` compares samples since the latest activation of
  each active campaign with its [admission thresholds](budgets.md).
  A high reading need not coincide with a job admission. Network pacing,
  intra-job peaks and per-campaign storage growth cannot be reconstructed
  from these readings.
* **Archive.** `archive_cursors` selects the active paged cursor where
  applicable and the legacy cursor for other pinned controls. It checks
  the stored metadata digests at the latest successful cursor and reports
  the next due time, errors and failures for each TIC. A missing cursor
  has no successful time. Unchanged inventories can advance the cursor
  without recording each poll. Historical cadence and present network
  availability remain unknown.
* **Backup.** The reported count and scheduled success come from worker
  settings. The optional directory argument additionally rechecks the
  newest logged direct child of that trusted directory using the
  [snapshot inspector](../scripts/mirror_backup.py). Check
  `latest_check` for `verified`. No matching log entry leaves the check
  unknown. A CLI backup may be more recent than the scheduled success.
  Neither a verified snapshot nor an uninterrupted sample sequence proves
  recovery on independent storage. Rehearse restore separately.

## First live capture and tests

The 2026-12-20 00:53:56 UTC capture saw 165 samples in closed slots, a
sample in the unfinished slot, 32 missing slots in five gaps, five worker
identities, one pause and resume, 37 completed attempts, five integrity
checks and no integrity alerts. One of 28 host CPU readings since campaign
activation reached the 85% threshold or higher. No sampled memory or disk
reserve threshold was crossed. All four stored archive inventories and the
278 files in the latest ordinary snapshot passed verification. The snapshot
was on the same disk. No archived interval had closed.

The first fixed window began 2026-12-19 18:18 UTC and ends December 21
at 18:18 UTC. The earliest projected end for 1,440 consecutive qualifying
samples was December 22 at 00:42 UTC, conditional on no further breaks.
Rerun after those times to inspect actual evidence. Acceptance 36 remains
open.

The following offline group passed 45 tests in 2.50 s on the development
Mac, including 19 [stability cases](../tests/test_stability.py). The tests
use disposable stores and exercise WAL capture, a stopped worker, gaps,
in-slot disruptions, synthetic completed and expired windows, tampering,
private log paths, backup corruption and active campaign limits.

```sh
PYTHONPATH=src .venv/bin/python -m pytest -q -rs tests/test_stability.py \
  tests/test_monitor.py tests/test_readiness.py tests/test_budgets_mirror.py
```
