# Operating the validation system

The development Mac has two [launchd user services](services.md).
Both were stopped on 2026-12-20 UTC at the owner's request. When started,
the [dashboard](http://127.0.0.1:8766/) and worker run independently.
The worker can supervise the bounded, offline [calibration](calibration.md).
Closing the browser or terminal leaves active jobs running while the host
is awake and the user remains logged in. Discovery beyond validation inputs
remains disabled.

## Daily checks

From the checkout use the installed executable. The default store is
`./data`. Put `--root /absolute/path` before the command for another store.
The [readiness auditor](readiness.md) gives a read-only summary.
The CLI and dashboard open SQLite with migrations enabled. Use the
matching installation and a single worker per store.

```sh
.venv/bin/exoseeker status
.venv/bin/exoseeker soak
.venv/bin/exoseeker verify
```

* Inspect worker availability, outstanding jobs, the latest archive
  synchronization, events and backup time. Status reports a stale
  heartbeat at 120 s. A long stage or host sleep can create a gap.
  Check `data/worker.log` for stage outcomes and `data/calibration.log`
  for child progress. Monitor `calibration.state` and the verified
  `calibration.report.completed` count independently of search jobs.
* The four searched stars, nine preprocessed observations, control
  reports and [signal groups](associations.md) have different meanings.
  The [held-out pilot](benchmark_pilot.md), [paired trials](paired_trials.md)
  and completed calibration are tracked separately. A synthetic recovery
  never creates an astronomical detection.
* The soak summary covers 48 hours, up to 1,440 two-minute UTC slots.
  Samples are taken between worker stages and retained for 14 days.
  Closed 48-hour intervals are summarized in `monitoring window` events.
  Long gaps with no samples can share one event. The `previous` field
  gives the latest archived interval, if one exists.
  Inspect missing slots, instance count, throttling, failures, expired
  leases and integrity alerts. Host network rates include other processes.
  Worker RSS excludes the separate calibration child. A complete chart
  cannot establish uninterrupted uptime or satisfy the entire acceptance
  requirement. The worker audits integrity at startup and every six hours
  when unpaused and within limits. The explicit verify command reports
  issues without scheduling repairs.

## Pause, stop and resume

| Intent | Command or action |
| --- | --- |
| Pause processing between stages | `.venv/bin/exoseeker pause` or System in the dashboard. This also suspends scheduled archive requests, scheduled backups and supervised calibration. |
| Resume normal processing | `.venv/bin/exoseeker resume`. A separate calibration pause remains in force. |
| Pause just the calibration | Use the study control in the dashboard. The active pair may finish first. Worker scheduling and backups continue. |
| Gracefully unload both matching Mac services | `.venv/bin/exoseeker stop`. Wait for termination before upgrading. |
| Load the installed pair on this Mac | `.venv/bin/exoseeker start --port 8766 --backup-dir "$PWD/backups"`. The installed worker's calibration option remains in effect. |
| Inspect a stopped worker's records | Use the CLI status command with the same store path. |
| Stop a foreground worker | Use Ctrl-C or SIGTERM. Shutdown takes effect between stages. |
| Manage installed Linux services | Follow the [systemctl procedure](services.md#linux-systemd-user-manager). |

Pause preferences persist across restarts. For an emergency experiment
stop, create an empty `PAUSE` file inside the checkout's
`results/calibration/` directory. The runner checks for it at pair
boundaries. Preserve the flag while investigating. To resume, move it
aside and clear any dashboard study pause and global worker pause.
A worker failure can leave a child running. The experiment's writer lock
prevents simultaneous writers. The revised supervisor checks recorded PID,
birth time, owner, working directory and full arguments before reusing a
surviving child. See [deployment scope](#deployment-scope).

## Calibration supervision

The installed worker runs with `--calibration-project` pointing to this
trusted checkout. It may execute code there. Protect the checkout and
environment from untrusted writes. Use a dedicated output tree per store.
The runner reads three existing light curves and publishes one immutable
checkpoint per pair under `results/calibration/`. The worker imports
verified progress into [SQLite](calibration_store.md) at polls. Dashboard
progress can lag the latest file. Only a completed experiment has a final
report. The dashboard's verified report download rechecks the entire
stored trial history before returning JSON. No manual approval is needed
between these prespecified stages.

A resource or lock deferral waits five minutes. Other failures back off
exponentially and quarantine after four failures without sufficient
verified progress. The supervisor checks for ten minutes without progress
while processing. Before `.venv/bin/exoseeker calibration-retry`, inspect
the logs, worker events, disk space, recipe, installed dependencies and
[restore options](recovery.md). The command releases a quarantine only.
It never replaces a checkpoint or relaxes integrity checks. A calibration
problem does not erase scientific jobs or pause ordinary human review.

## Command reference

| Command after .venv/bin/exoseeker | Effect |
| --- | --- |
| migrate | Initialize or upgrade the selected SQLite store. Back up before upgrades. |
| validate | Schedule the five development runs and execute ready work once. Check existing hashes and reuse valid work. Use with the continuous worker stopped. |
| drain | Execute ready work once with the continuous worker stopped. Future retries wait for another run. |
| worker --backup-dir /absolute/backups | Foreground continuous worker with pinned CAOM synchronization and scheduled snapshots. Add `--calibration-project /absolute/checkout` only for the authorized experiment and existing input files. |
| dashboard --port 8766 | Foreground IPv4 loopback API and web UI. The CLI default is 8765. |
| files | List completed jobs' object paths, TIC and stage. |
| retry JOB_ID | Make a failed, quarantined or deferred job ready after diagnosing the cause. |
| catalogs | Refresh the five catalogs for completed controls. Preserve prior and incomplete checks. |
| associate | Index completed BLS and attached TLS evidence without searching again. Keep manual grouping history. |
| attach-tls / attach-fit / attach-gaia / attach-pixels FILE ... | Import local experiment JSON. Import the matching Gaia evidence before pixel diagnostics. |
| attach-validation STUDY | Archive a completed pilot, paired, multi or single study. See [import instructions](#archive-a-completed-study). |
| export results/validation | Write hash-named control ZIPs with supplements. Private notes stay out of these exports. |
| calibration-export NEW_DIRECTORY | Verify and reconstruct the latest mirrored calibration in an unused directory. |
| backup DIRECTORY / restore SNAPSHOT | See [recovery](recovery.md). |

Without installed matching macOS services, `start` launches a detached
worker and dashboard and `stop` manages only those recorded sessions.
The detached pair omits calibration supervision and automatic login
startup. Check `data/worker.session.log` and `data/dashboard.session.log`
for startup failures. Repeating a detached start with identical options
reuses the pair. Stop it before changing options. For detached sessions
only, `start --no-sync` suppresses scheduled inventory and catalog requests.
Already queued downloads may still use the network.

## Archive a completed study

Use the commands for the available studies from the repository root.
Each command reads local files under `results/<study>/` and `config/` and
returns a study ID and file count. Use `--results /path/to/results` for
the parent directory of a study and `--config /path/to/config` for its
configuration directory. The commands do not launch experiments or
contact archives. Use a schema 9 installation for the last two imports.

```sh
.venv/bin/exoseeker attach-validation pilot
.venv/bin/exoseeker attach-validation paired
.venv/bin/exoseeker attach-validation multi
.venv/bin/exoseeker attach-validation single
.venv/bin/exoseeker verify
```

The [pilot](benchmark_pilot.md) and [paired](paired_trials.md) imports
check the prespecified protocols, input identities and report contents.
The paired import also needs the three original light curves in the
selected store. For [TOI-270](multi.md) and [TOI-2180 b](single.md) the
importer requires the exact [file checksums](../src/exoseeker/system_pins.json),
including original FITS products, configurations, measurements and plots.
It assembles the single-event report from the verified blind measurement,
score, configuration and reference while preserving the originals. Rebuilt
plots or reports can differ at the byte level. If a pin fails, locate the
original files and investigate the mismatch. Keep the published pins.

Repeated imports of identical manifests reuse the same study record.
The dashboard offers the archived study ZIPs separately from control
reports. Attached files enter the next snapshot. Unattached files need
separate archival. No study import changes the signal groups or launches
a discovery campaign.

## Resource limits and failures

* The core worker handles one job at a time. A scheduled light curve
  has an 8 MiB limit. The optional [pixel check](pixels.md) separately
  pins a 57,038,400-byte product. Allow a second after each download
  attempt and two seconds after inventory reads. Archive clients check
  HTTPS certificates and bound responses. Unpinned releases remain
  ineligible. Never edit historical checksums to bypass a failure.
* `--poll 15` controls idle seconds (1–60). `--sync-hours 24` controls
  CAOM reconciliation (1–168 h). One complete page per host must fit
  within 500 records and 1 MiB. Failures back off from five minutes to
  the configured interval. `--catalog-days 7` schedules catalog checks
  when idle after reports exist. Zero disables catalog polling.
  `--sync-hours 0` disables both scheduled network checks.
* `--reserve-mb 1024` (minimum 100) and `--memory-percent 95` gate new
  stages. The [experiment budget](calibration.md) applies separately.
  These checks run at boundaries. Allow extra headroom for active jobs,
  SQLite WAL, logs and snapshots. `--tries 4` (1–10) limits consecutive
  failures. Retriable jobs start with a ten-second delay and exponential
  backoff. Bad inputs may quarantine immediately. Only dependent
  descendants are blocked.
* Scheduled backups are due daily and after calibration completion.
  `--snapshot-cap 14` (1–365) suspends scheduled copies at the cap.
  Protect and archive verified copies independently. No automatic deletion
  of science data or snapshots takes place. The dashboard's **Request
  backup** queues work under the same limits. The CLI's immediate
  `backup DIRECTORY` command has no snapshot count limit.
  See [backup policy](recovery.md#scheduled-backups).
* Keep the dashboard on a trusted single-user host. Do not expose the
  server publicly, proxy it externally or serve the data directory.
  The local application has no user authentication or AI client.

## Deployment scope

The initial 18:18 UTC launchd installation on 2026-12-19 predates the additional
[supervisor recovery](../src/exoseeker/experiment.py) and [scheduled
retry safeguards](../src/exoseeker/worker.py) and schema 9. The rebuild, migration and restart completed
at 18:31:35 UTC. The supervised calibration resumed from trial 454. Check the
[deployment record](implementation_status.md) for the latest completed
maintenance. A commit alone does not update an installed non-editable
package. Never synchronize an environment under an active worker. See the
[upgrade sequence](installation.md).

## Later-visit controls and review requests

The existing live store already contains the registered plan. For another
installation of the locked build, finish the standard controls first.
Inspect and register the exact plan from the repository root.

```sh
.venv/bin/exoseeker campaign check config/return_campaign.json
.venv/bin/exoseeker campaign register config/return_campaign.json
.venv/bin/exoseeker campaign list
```

Registration returns the ID, revision and state. It starts paused on first
registration. The [Campaigns tab](http://127.0.0.1:8766/#campaigns) records
a reason for every change. Resume the named version for continuous checks.
Alternatively pass the returned values to the CLI.

```sh
.venv/bin/exoseeker campaign resume "$id" --revision "$revision" --reason "Run pinned later-visit controls"
```

Use the latest revision for each transition. Pause takes effect between
jobs. Retiring requires a second confirmation in the dialog or the CLI
flag `--confirm-retire` and permanently closes the version. No transition
allows arbitrary input or starts a survey. A shared stage can still run
for another active campaign. Global pause takes precedence. Missing or
changed releases cannot replace a pin. See [limits](budgets.md).

If the verified [return products](return_visit.md) already exist in
`results/returns`, use `campaign seed results/returns` before resuming
to avoid another transfer. The continuous worker can also retrieve them
when their published identities match. The optional study importer
`attach-validation prospective` requires all frozen files on disk.
Use [the next-partition guard](../scripts/next_partition.py) on future
cohorts. Retain the original split code for historical replay.

In **Review**, request a [1.25-day detrending comparison](sensitivity.md)
or a catalog recheck. The worker owns the computation. The original report
remains intact and its evidence ZIP gains a verified supplement. Repeating
an identical request reuses the job. The catalog action groups requests
across all completed controls, with at least one hour between manual
refreshes. New reports can independently trigger an earlier scheduled
check. A disabled network schedule or a global pause delays requests.
The **System** retry control accepts only failed or quarantined jobs.
Inspect the error and address its cause before retrying.

## Dashboard release on this Mac

On 2026-12-20 UTC the dashboard alone was reloaded. Both LaunchAgents
still use the same console executable, working directory and store.
The worker definition uses the historical installation. Its 27 top-level Python
files match commit `eeb656e`. The dashboard LaunchAgent sets a private
`PYTHONPATH` to the archived `src` tree from `b446ca7` and disables
bytecode writes. This avoids modifying the environment or loading edits
from an active checkout. Ignore this machine-specific section for a fresh
installation of both roles from the current source.

Check the active release, running worker and stored evidence as follows.

```sh
domain="gui/$(id -u)"
label=local.exoseeker.dashboard
release="$HOME/Library/Application Support/ExoSeeker/dashboards/b446ca72b99a1d414cf8766256c5b4b0799ab872"
launchctl print "$domain/$label" | grep -E 'pid =|PYTHONPATH|state ='
launchctl print "$domain/local.exoseeker.worker" | grep -E 'pid =|state ='
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$release/src" .venv/bin/exoseeker verify
```

The last command includes journal validation. The original worker can
copy all SQLite tables in scheduled snapshots. Its older verifier lacks
the journal checks. Use the updated source when verifying a snapshot,
building a private [kit](recovery.md#snapshots-from-an-earlier-worker)
or restoring from it. Keep notes and backups on trusted private storage.

The owner-only release directory contains `previous.plist` and
`dashboard.plist`. To reproduce its source in a new private directory,
extract `git archive b446ca7 src/exoseeker` there. The dashboard environment
points to the absolute path of that directory's `src`. Keep the dependency
lock and worker executable unchanged while either service runs.
For rollback, first save any in-progress notes and compare the installed
definition to the saved dashboard definition. Preserve any subsequent
changes. In a maintenance window, unload **only** the dashboard per
[service control](services.md#native-macos-control-of-one-role). Restore
the verified previous definition with owner-only permissions, check
`plutil -lint` and bootstrap that role. Recheck the listener and worker.
The old UI cannot read case histories. Retain the new release and data.
Rollback and a fresh login with this release remain untested.
