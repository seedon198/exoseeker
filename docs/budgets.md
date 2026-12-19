# Campaign resource limits and external backup checks

## Admission and transfers

[Budget](../src/exoseeker/budgets.py) accepts exactly six integer fields.
Missing keys, extra keys, floats, strings, booleans and out-of-range values
are errors. Example limits for a bounded development control follow.

| Field | Inclusive range | Example | Meaning |
| --- | ---: | ---: | --- |
| cpu_percent | 1–100 | 85 | Defer at or above this sampled host CPU load. |
| memory_percent | 1–100 | 90 | Defer at or above this host memory usage. |
| reserve_mb | 100–1,048,576 | 1024 | Minimum remaining free MiB on the store volume. |
| storage_mb | 1–1,048,576 | 4096 | Keep estimated store size below this many MiB. |
| requests_per_minute | 1–60 | 30 | Minimum spacing is 60 seconds divided by this number. |
| bytes_per_second | 1,024–1,073,741,824 | 1048576 | Pace delivered identity-encoded payload bytes. |

Call `Budget.from_dict(config)` before accepting work. Call
`pressure(store, budget, incoming_bytes=estimate)` before admission.
A nonempty reason defers the operation. Estimate the peak additional
temporary, final and database bytes. The checks never sleep for a CPU
sample. CPU is sampled since the previous psutil read on the calling
thread. A first or closely spaced sample can be uninformative.

Storage is rescanned under `store.root` only, counting the larger of
logical and allocated bytes per entry, including partial files, SQLite
and logs. Links, special entries and unreadable trees defer work. A
sibling experiment tree or backup directory affects free space on its
volume but does not consume this store cap. These are admission estimates.
Active operations and unrelated writes can exceed them. Maintain extra
headroom and independent snapshot capacity. No evidence is auto-deleted.

* Call `reserve_request(store, budget)` immediately before each archive
  request. Zero debits a slot. A positive return gives seconds before
  retrying admission. For an interruptible wait use `wait_request` instead,
  including at each approved redirect.
* Iterate `chunks(store, budget, reply, max_bytes=remaining)` for streamed
  replies. Require identity encoding, socket timeouts, URL validation and
  a bounded product size at the caller. Subtract the retained prefix on a
  resumed transfer. The helper groups short frames into blocks up to 64 KiB
  or a quarter-second of payload, whichever is smaller. The 40-second
  block deadline is checked when frames arrive. Network reads still need
  transport timeouts. The optional `stop` event interrupts pacing waits.
* SQLite settings `budget_request_ns` and `budget_bytes_ns` hold the next
  available UTC Unix nanosecond timestamps for all callers sharing that
  store. A short write transaction serializes each grant. Waits occur
  after commit. An interrupted grant remains charged through its deadline.
  Invalid values or deadlines over 60 seconds ahead require investigation.
  Keep the host clock accurate. The requesting budget sets each slot's
  duration. Use consistent limits for a common aggregate policy.
* These controls apply to participating transfers. Legacy clients, other
  stores, transport overhead and buffering are outside the byte accounting.
  A sufficiently low byte limit can exceed an archive client's overall
  timeout. Test the chosen bounds before deployment.

## Copy a verified snapshot to a different disk

The [mirror utility](../scripts/mirror_backup.py) handles one trusted,
timestamped database snapshot with its exact object set. The
[recovery kit](recovery.md#private-migration-kit), source code, service
configuration and unattached files still need independent protection.
Backups contain private notes. Select a trusted, private, already mounted
external volume on macOS. Keep its manifest digest separately.

```sh
snapshot="$PWD/backups/20261219T204605Z-4505f9a8"
volume="/Volumes/Research"
.venv/bin/python scripts/mirror_backup.py "$snapshot"
.venv/bin/python scripts/mirror_backup.py "$snapshot" --volume "$volume"
```

The first command verifies local bytes. The second checks the exact
mount, disjoint physical drives via diskutil (including APFS backing
stores) and room for the copy plus 1 GiB. Both are read-only. Use the
actual intended snapshot and volume. If preflight succeeds, request
the copy explicitly.

```sh
.venv/bin/python scripts/mirror_backup.py "$snapshot" --volume "$volume" --copy
.venv/bin/python scripts/mirror_backup.py "$snapshot" --volume "$volume"
```

The utility stages under an owner-only `ExoSeeker` directory, checks
the staged snapshot and volume, flushes files and publishes by rename.
It verifies again after publication. Repeated calls verify an existing
copy without replacing it. Failed copies can leave hidden `.partial-*`
directories for inspection. The utility never mounts, prunes, uploads
or deletes. It refuses uncertain physical identity, same-device copies
and unsupported platforms for mirroring. Independently rehearse
[restore](recovery.md#snapshot-and-restore) on an unused path.

## Measured checks · 2026-12-19 UTC

A local scan counted 198,986,208 store bytes in 9.3 ms. An in-memory
524,288-byte mock response through a temporary store at 1 MiB/s took
0.553 s. A reopened store retained 1.44 s of the initial two-second
request interval. These are single measurements, excluding real traffic.

The local example snapshot passed verification, 204 files and 141,425,747
bytes, manifest SHA-256
`c3ee83904d6b53b14e660dc03705bac6d2143c375dfe53e5a99ced844aca3748`.
It resolves to internal disk0. No external physical disk was listed.
No external copy or mount occurred. Independent storage remains unverified.

An initial workspace run had four setup errors while the new schema
referenced an unfinished campaign module. After that module became
available, 18 [budget](../tests/test_budgets.py) and
[mirror](../tests/test_budgets_mirror.py) tests passed. These include
concurrent request admission, cancellation, restart, over-limit and
stalled streams, corruption, interrupted copy, and restore with simulated
device separation on disposable directories. Ruff checks passed.

```sh
.venv/bin/python -m pytest -q tests/test_budgets.py tests/test_budgets_mirror.py
```
