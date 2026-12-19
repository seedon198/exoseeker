# Recovery runbook

For a process crash or loss of power start the same worker and root.
Startup checks SQLite integrity, foreign keys and all completed object
hashes. An unfinished claim is eligible again on expiry (90 s from the last
renewal, normally renewed every 30 s). Stale tokens cannot commit. A failed
download can reuse an earlier partial for that exact job after checking
the server's byte range. HTTP 200 restarts it. The finished SHA-256 must
match the pin, including after a resume. Other stages restart as one unit.
The restart bound for search is currently one host and sector set.
There is no claim of instruction-level continuation.

## Snapshot and restore

Use trusted local filesystems. Keep an independent off-machine copy, the Git
revision, uv.lock and any experiment JSON. A backup uses SQLite's online
backup API, then copies the immutable objects referenced by that snapshot,
checks database consistency and every digest and publishes a new directory.
SHA-256 checks detect accidental changes. They do not authenticate an untrusted
snapshot. Never restore one from a stranger.

```sh
.venv/bin/exoseeker backup /Volumes/Research/exoseeker-backups
# Substitute the returned timestamped path. Always select a fresh destination.
.venv/bin/exoseeker --root /path/to/recovered restore /Volumes/Research/exoseeker-backups/SNAPSHOT
.venv/bin/exoseeker --root /path/to/recovered verify
.venv/bin/exoseeker --root /path/to/recovered status
```

Stop old workers before switching roots. The restore creates a new store,
expires inherited running leases and retains a pause if present. Check
report counts and sample evidence hashes. Test drain on the restored root,
then repoint the service. Keep the original until the replacement is
independently verified. If migrating to another host, reinstall the same
revision and dependency lock, rebuild service definitions and confirm paths,
permissions, clock and mounted storage. Never copy just state.sqlite from a
running system.

* Missing or damaged object — inspect verify, then run drain. If a rebuild
  would change a historical digest, recover the original from a backup.
  Reprocessed or withdrawn archive bytes cannot be silently substituted.
* Corrupt database, failed disk, reinstall or accidental deletion — preserve
  the damaged directory including WAL and SHM, stop writes, restore the last
  verified snapshot on a healthy volume. Without an independent copy there
  may be permanent loss. A backup on the same disk cannot cover disk loss.
* Logs, temporary partials, exported copies, external source code and
  standalone experiment results are outside the database backup. Archive
  the latter two separately. No automated deletion of historical evidence.

Schema 5 snapshots include attached experiment payloads, catalog snapshots,
review history and the original verified target pixel object. Restoring
recreates the pixel cache for the experiment. Session PIDs, lock files
and live heartbeat state are not transferable. Unattached results, including
injection trials, require separate archival. For missing supplements or a
changed source asset, restore from a verified snapshot. The worker cannot
reconstruct these independent experiments from its processing graph.
