# Recovery runbook

For a process crash or loss of power, check the [service manager](services.md)
and resume the same worker and root if needed. The current Mac requires
the user to sign in after reboot. Startup checks SQLite integrity,
foreign keys, completed object hashes, catalog and study attachments,
signal associations and any calibration mirror. An unfinished claim is
eligible again on expiry (90 s from the last
renewal, normally renewed every 30 s). Stale tokens cannot commit. A failed
download can reuse an earlier partial for that exact job after checking
the server's byte range. HTTP 200 restarts it. The finished SHA-256 must
match the pin, including after a resume. Other stages restart as one unit.
The restart bound for search is currently one host and sector set.
There is no claim of instruction-level continuation.

## Scheduled backups

The continuous worker needs `--backup-dir` outside the store. The Mac
deployment uses this checkout's `backups/`. Keep verified independent
copies on another volume. The worker attempts a scheduled snapshot when
unpaused, within resource limits and due. The [current scheduler](../src/exoseeker/worker.py)
uses 24 hours since the last scheduled success, a more recent calibration
completion or a pending dashboard request. A CLI backup updates the visible
backup time independently.
See [deployment scope](operations.md#deployment-scope) for upgrade timing.

* **Request backup** in System records a request for the running worker's
  configured directory. Duplicate pending requests coalesce. A request
  can wait for resume, resources or retry backoff. Verify publication
  from the backup timestamp and event history. The dashboard count
  reflects the worker's latest check and can lag external file moves.
* The scheduler counts immediate child directories containing
  `manifest.json`, including CLI snapshots. At the default cap of
  14, automatic copies stop and a failure is logged. Archive verified
  snapshots outside the destination to free slots. There is no automatic
  pruning. CLI backups have no count limit.
* The scheduler estimates space from the database page count and object
  sizes. It checks the destination for this estimate plus the configured
  reserve (default 1,024 MiB). Allow additional headroom for growth and
  temporary files. Check external volumes are mounted before use.
* It stores a five-minute retry delay before copying. Failed attempts
  retry after 5, 10, 20, 40 and then 60 minutes, subject to worker
  availability. Check events for `backup failure`. A gap in recent
  snapshots requires investigation even if the worker is healthy.

## Filing older local copies

When the scheduled directory nears its count limit, preview the exact
names, sizes and checksums using the [archive tool](../scripts/archive_snapshots.py).
Use a private, trusted directory on a local POSIX filesystem. Keep the
newest copies and any paths that another process still uses. For example,
to leave five recent snapshots in the scheduled directory, run the first
command, inspect the list and use the second to file the older snapshots.

```sh
.venv/bin/python -m scripts.archive_snapshots backups --keep 5
.venv/bin/python -m scripts.archive_snapshots backups --keep 5 --apply
```

The tool verifies every timestamped root snapshot, including the newest,
before moving any. It checks each moved snapshot again on both sides of
a same-filesystem rename into `backups/history/`. Use
`backups/history/NAME` as the restore or mirror source for an archived
snapshot. The original backup event records its path at creation. No
snapshot bytes are deleted. This frees scheduler slots only. Keep watching
disk usage and mirror to [independent storage](budgets.md). Only one
archive process can hold the directory lock. Avoid other file changes or
running a backup during filing. After interruption inspect both locations,
verify any already filed copies with `scripts.mirror_backup` and repeat
the preview. A name collision stops the operation. The worker refreshes
the count on its next scheduled or requested attempt.

## Snapshot and restore

Use trusted local filesystems. Keep an independent off-machine copy, the Git
revision, `uv.lock`, configuration, service options and unattached experiment
files. A [backup](../src/exoseeker/backup.py) uses SQLite's online backup
API, copies immutable objects referenced by that snapshot, verifies the
database, research attachments and object digests, flushes staged files
and publishes a new directory by rename. The manifest contains the
database SHA-256, object hashes and environment. The live backup event
and timestamp are written after publication. A restored backup may
therefore show the previous backup time.
SHA-256 checks detect accidental changes. They do not authenticate an untrusted
snapshot. Never restore one from a stranger.

```sh
.venv/bin/exoseeker backup /Volumes/Research/exoseeker-backups
# Substitute the returned timestamped path. Always select a fresh destination.
.venv/bin/exoseeker --root /path/to/recovered restore /Volumes/Research/exoseeker-backups/SNAPSHOT
.venv/bin/exoseeker --root /path/to/recovered verify
.venv/bin/exoseeker --root /path/to/recovered status
.venv/bin/exoseeker --root /path/to/recovered calibration-export /path/to/unused-export
```

The restore requires an unused destination. It verifies the snapshot and
staged copy, applies pending migrations, expires inherited running leases,
clears transient worker state and retains pause preferences. It rebuilds
the pixel cache from an attached source object when available. Check
report counts and hashes, study IDs, notes, dispositions and signal
groups. The optional calibration export checks and reconstructs the latest
mirrored checkpoint files into a separate unused directory. A store with
no calibration mirror returns null.

Stop the old services before switching roots. Keep the original until the
replacement is independently verified. If migrating to another host,
reinstall the same revision and dependency lock, rebuild service definitions
and confirm paths, permissions, clock and mounted storage. Never copy just
`state.sqlite` from a running system.

## Experiment recovery

* Attached study objects, source assets, supplements, calibration records,
  catalog snapshots, review and group history and any [case history](casebook.md)
  travel with the snapshot. Verify a copy containing cases with a release
  that understands the casebook extension.
  The [calibration mirror](calibration_store.md) stores verified files up
  to the latest observed count. The working `results/calibration/` tree
  can contain newer pairs. Preserve it when available.
* With the original environment and inputs, the supervisor can reconstruct
  acknowledged checkpoints in a fresh working directory and continue
  from there. It checks existing summaries before reconstruction and
  refuses conflicting files. Preserve conflicting directories for
  comparison with an independent export. Never share the same output
  tree between two workers. If unmirrored files are lost, any work beyond
  the restored count may need repeating.
* The worker cannot regenerate a missing independent study, supplement
  or verified pixel asset through the core job graph. Restore original
  bytes from a trusted snapshot. A file-based `PAUSE` in the experiment
  directory is external to SQLite. Recreate it before starting services
  if that stop is still required.

## Failure scenarios

* Missing or damaged job object — inspect verify, then allow the worker's
  integrity audit to requeue that stage. For a stopped worker use
  `.venv/bin/exoseeker drain` against the intended root. If a rebuild
  would change a historical digest, recover the original from a backup.
  Reprocessed or withdrawn archive bytes cannot be silently substituted.
* Corrupt database, failed disk, reinstall or accidental deletion — preserve
  the damaged directory including WAL and SHM, stop writes, restore the last
  verified snapshot on a healthy volume. Without an independent copy there
  may be permanent loss. A backup on the same disk cannot cover disk loss.
* Logs, partials, session files, exported copies, source code and
  unattached results are outside this backup. Archive diagnostic logs
  separately when needed. Recreate service definitions and locks through
  normal installation and startup.

## Recovery checks · 2026-12-19 UTC

The live snapshot `backups/20261219T181844Z-c1e9d941` was restored to an
isolated store with the attached evidence and 24 calibration pairs.
The 25 reconstructed files for the recipe and trials matched the
originals. A separate software rehearsal with mock measurements exercised
all 4,638 indices and snapshot restores at counts 1,998, 3,999 and 4,638.
Final replay added no pairs. This rehearsal tested checkpoint handling
only. It supplies no measured scientific outcomes, power-loss test or
independent storage guarantee.

## Private migration kit

The [kit builder](../scripts/recovery_kit.py) bundles a **trusted, already
verified** matching-release snapshot with Git history up to the current revision
and present files from named supplemental study directories. It includes
the lockfiles and configuration in Git. It checks the snapshot's Python
source hashes, records identical numbered copies, rejects divergent ones
and uses an explicit file inventory with digests. It requires a committed
implementation. The independent datasets are optional. The validation kit
has a 512 MiB, 4,096-file ceiling. Internal file hashes cannot authenticate
a malicious replacement. Store the manifest digest separately. Keep the
kit private, as it includes Git history, evaluations and notes. Never upload
it to a public repository.

One verified local kit is `backups/kit-20261220T000518Z`. Its manifest
SHA-256 is `276378359bcf79a3b1645e6f403ce324a971966f4d50914d09d36d34f65e1c36`.
It contains 537 indexed files, about 250 MiB. Check this private copy with
`.venv/bin/python scripts/recovery_kit.py backups/kit-20261220T000518Z`.
The clone and offline install from the existing uv cache reproduced the
file inventory and scientific results on the same Mac.
The earlier kit `backups/kit-20261219T183135Z` represents only trial 454.
Preserve its historical snapshot separately.

To build a separate copy, use a fresh destination and set `snapshot` to
a verified snapshot from the matching release. The default v1 format
requires the complete set of top-level Python files in `src/exoseeker`
and their SHA-256 hashes to match the bundled Git commit. A later added
module also breaks that match. The tool never selects an older revision
automatically.

```sh
kit="$PWD/backups/kit-$(date -u +%Y%m%dT%H%M%SZ)"
PYTHONPATH=src .venv/bin/python -m scripts.recovery_kit "$kit" --snapshot "$snapshot"
PYTHONPATH=src .venv/bin/python -m scripts.recovery_kit "$kit"
```

### Snapshots from an earlier worker

If a separately installed worker wrote the snapshot while the checkout
advanced, identify an ancestor whose Python sources match that worker.
Use `--worker-revision` only when building. Supply a Git commit ID or
an unambiguous prefix of at least seven hexadecimal characters. The
following example uses the existing December 20 snapshot and a commit
that matched its 27 Python files. Choose a fresh directory every time.

```sh
kit="$PWD/backups/kit-$(date -u +%Y%m%dT%H%M%SZ)"
PYTHONPATH=src .venv/bin/python -m scripts.recovery_kit "$kit" \
  --snapshot backups/20261220T005201Z-fcc5f5f7 \
  --worker-revision 20d5b2061204bad492c27f8e4a6067a2a293dc1b
PYTHONPATH=src .venv/bin/python -m scripts.recovery_kit "$kit"
```

This creates a v2 manifest with two full commit IDs. `revision` identifies
the bundled HEAD, including the verifier, casebook support and study
configurations. Calibration and study pins still use that commit.
`worker_revision` identifies a matching source tree for the snapshot
writer. Verification checks its ancestry inside a temporary bare repository
populated from the bundle and checks every Python file against the
snapshot. The worker ID cannot be overridden during verification.
Keep both IDs and the trusted manifest digest. Multiple commits may have
identical Python files. This comparison alone cannot date an installation,
identify the dashboard release or verify unrecorded assets.

Use the newer checkout for verification and a private test restore. Keep
the earlier revision and its lock available for reproducing the worker.
Review compatibility before enabling any services.

On 2026-12-20 UTC, focused tests built v1 and v2 kits in a disposable Git
repository with an empty test store. They covered mismatched inventories,
changed hashes, unrelated commits and edited manifests. Read-only checks
also verified all three existing v1 kits with 416, 537 and 600 files.
No operational v2 kit was built in that exercise.

### Test a restore

To rehearse on a clean installation, set `kit` to the absolute path of
a trusted kit and run the following from a private working directory
where `recovered` does not exist. Check the trusted manifest digest and
code bundle before executing the code. The clone has a detached HEAD.
Use the recorded Python version. An installation without an existing uv
cache may require downloading the locked open-source dependencies.

```sh
git clone "$kit/code.bundle" recovered
cd recovered
uv sync --locked --no-editable
.venv/bin/python scripts/recovery_kit.py "$kit"
.venv/bin/exoseeker restore "$kit/snapshot"
.venv/bin/exoseeker verify
cp -R "$kit/results" ./results
.venv/bin/exoseeker calibration-export results/calibration
.venv/bin/exoseeker status
```

The kit intentionally omits the live experiment directory. The export
reconstructs only its acknowledged prefix, isolated from other studies.
The original host must remain the sole producer for that study until a
deliberate migration. Do not load the new services on top of the originals.
Kits exclude Python wheels, operating system settings, login definitions,
temporary process data, private environment variables and archive credentials.
Make a new copy after new checkpoints. A local kit is vulnerable to the
same disk failure as the project.

## Isolated crash check

`scripts/check_calibration_restart.py` accepts a trusted snapshot with an
empty job queue and at least eleven trial slots left. It uses a new
temporary checkout subset, an independent restored database, no archive
polling and a separate study output directory. The command stops only
processes it started. It checks progress, recovery of the original child,
job attempt counts and integrity. It requires a matching study recipe.

```sh
.venv/bin/python scripts/check_calibration_restart.py backups/20261219T183135Z-e5043741
```

## Primary shape study

The standalone [24-control study](blind_vetting.md) runs outside the
worker. The [private kit](../scripts/recovery_kit.py) includes the 63
files named by the [frozen inventory](../config/blind_archive.json)
if `results/blind` exists. It refuses a partial or changed study. Five
draft catalog files from before selection are excluded. The Git bundle
carries the matching protocol and software. A database snapshot alone
does not include the study. Verify the recovered copy offline with the
matching checkout and locked environment.

```sh
.venv/bin/python -m experiments.blind.evaluate_audit --folder "$kit/results/blind"
```

### Submission centre recovery rehearsal

On 2026-12-20 UTC, the private v2 kit
`backups/kit-submissions-20261220T011852Z` was built from the 00:52:01
snapshot and verified again. The bundled revision was `b446ca7`, with
`eeb656e` specified for the Python files of the earlier worker. All
600 indexed files verified. The recovery manifest SHA-256 was
`e522c148c1a575773f0bacd9f904d51c2d50dde4c4bd4d88736a9afadd1ff8f3`.
It predates any private case entries. The [case history tests](casebook.md)
used disposable copies for write and restore checks. Keep the kit
private and copy it to independent media when available. The local disk
remains a single point of failure.
