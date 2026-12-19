# Operating the validation system

Use the installed binary from [installation](installation.md). Place
`--root /absolute/path` before the command to select a store. Default is
./data. Use one worker per store on one trusted machine. Running two
supervisors against one root could duplicate polling and confuse status.
Never run two versions of the pipeline against the same live database.

| Command after .venv/bin/exoseeker | Effect |
| --- | --- |
| migrate | Initialize or upgrade SQLite. All store opens run pending migrations. Back up before software upgrades. |
| validate | Enqueue the five development runs, execute ready work, exit. Repeats check hashes and skip valid work. |
| worker --backup-dir /absolute/backups | Run independently, check MAST for the four allowed TICs when idle and attempt daily snapshots. |
| drain | Execute ready work without requesting new inventories. Future retries wait for another run. |
| pause / resume | Persist the desired state. Finish the active stage before stopping new claims. |
| status / files | Print JSON status or object paths with host and stage. Times are UTC Unix seconds. |
| verify | Check SQLite and completed object hashes without scheduling repairs. |
| retry JOB_ID | Make one quarantined, failed or deferred job ready after diagnosing the cause. |
| dashboard | Start a read-only process on IPv4 loopback port 8765. |
| export results/validation | Write verified, content-named ZIP copies. Refuse conflicting files. |
| backup DIRECTORY / restore SNAPSHOT | See [recovery](recovery.md). |

Use Ctrl-C or SIGTERM for foreground graceful shutdown. Use the manager for
a background worker, following [services](services.md). The worker checks
for shutdown between stages. Sleeping computers do no processing. No discovery
service, scheduled task, login item or public endpoint was enabled on setup.

## Limits and troubleshooting

* Default single serial queue, one download at a time. 8 MiB maximum per
  product. One second after a download attempt, two seconds after inventory
  reads. Requests use HTTPS certificate validation and ignore ambient
  credentials and proxies. Only MAST and listed STScI public S3 hosts are
  allowed for product responses. A new redirect host needs review.
* --poll 15 sets idle seconds (1–60). --sync-hours 24 sets the control
  reconciliation interval (1–168 hours, zero disables). A single CAOM page
  per host is accepted only when complete within 500 rows and 1 MiB.
  Metadata changes are recorded. Unpinned releases remain ineligible.
  Polling failures back off from five minutes to the configured interval.
  A successful query without a matching product will not schedule it.
* --reserve-mb 1024 (minimum 100 MiB) and --memory-percent 95 guard new work.
  They inspect free disk and host RAM before stages. There is no mid-stage
  process memory guarantee. Leave space for logs and SQLite even if paused.
  --tries 4 (1–10) bounds consecutive errors. Bad input can quarantine
  immediately. Retriable errors back off from 10 seconds, doubling up to
  one hour. Inspect status, events and rotating data/worker.log first.
  A quarantined parent blocks its own descendants only. Check for changed
  upstream bytes before retrying. Never edit a historical checksum in place.
* --snapshot-cap 14 (1–365) suspends new scheduled snapshots at the cap and
  records an event. Archive snapshots to independent storage before moving
  them out of the backup directory. Manual snapshots are uncapped. A first
  scheduled backup may precede ingestion. Back up after validation too.
* Data, logs, backups and result exports are ignored by Git. Restrict file
  permissions. Dashboard has no user authentication and is suitable only
  on a trusted single-user computer. No external proxy or public bind.
  AI requests are zero by construction, with no AI client in the pipeline.
