# Incremental public TESS inventory

## What the caller gets

[Migration 010](../src/exoseeker/010.sql) isolates archive metadata from
processing permissions. [The adapter](../src/exoseeker/inventory.py) accepts
one explicit positive integer TIC per call. There is no all-sky mode. The
caller controls target selection, disk and compute admission, and the
decision to use updated products. The adapter cannot download photometry,
substitute a release, mark a target searched or queue any analysis.

* `sync_page(store, tic, *, interval=86400, page_size=100, max_rows=1000,
  min_spacing=2, budget=None)` makes zero or one metadata POST. Returns
  the cursor plus an action (`idle`, `busy`, `staged`, `complete` or
  `error`) and `changed`. Change means a new terminal set of eligible
  metadata, including an initial or empty set. Skipped rows do not enter
  the digest. Poll again when due. Do not loop until a request succeeds.
* `status(db, tic)` exposes the latest snapshot digest, next page (starts
  at 1), page size, filtered total, consecutive failures, sanitized error
  and UTC Unix seconds for lease expiry, last successful reconciliation
  and next request. A missing cursor has no success and is due immediately.
  A future due time may reflect backoff. Gate admissions on a recent
  success, complete scan and no pending error.
* `current(db, tic)` reads the last complete public set in sector and
  product order, even during a refresh. Empty results require checking
  status to distinguish no successful census from a completed empty set.
  Preserve each returned digest. Match on TIC, sector, product, observation
  group and release. If multiple versions coexist, the adapter returns
  all of them. Any subsequent download must verify the actual bytes.
* `invalid(db)` verifies staged digests, last history pointer and all
  published manifests and referenced product versions in a read transaction.

## Source contract

Checked on 2026-12-19 UTC against [MAST v0](https://mast.stsci.edu/api/v0/index.html),
[filtered CAOM service](https://mast.stsci.edu/api/v0/_services.html),
[request paging and server caching](https://mast.stsci.edu/api/v0/class_mashup_1_1_mashup_request.html),
[CAOM column definitions](https://mast.stsci.edu/api/v0/_c_a_o_mfields.html)
and [TESS product documentation](https://heasarc.gsfc.nasa.gov/docs/tess/data-products.html).
Submit a form field `request` containing JSON to
[the invoke endpoint](https://mast.stsci.edu/api/v0/invoke), using
`Mast.Caom.Filtered` with exact target name, TESS collection and SPOC
provenance. Request one-based pages. No credentials, redirect following
or cache clearing. Credentials were unnecessary for this public query.
The following limits are local choices. No service-wide guaranteed request
rate was established.

Count every returned group when checking paging. Retain only the group
ID for restricted, fast-cadence and DV rows during staging. A publishable
row must have public rights, 120 s exposure, a numeric release MJD, matching
TIC, sector and observation ID, and the exact TESS light-curve URI form
observed in the archive. Reject unexpected schemas or malformed rows.
`obsid` is the numeric product group, `obs_id` the mission identifier.
`version` preserves the four filename digits. The digest includes both
identifiers, filename and release MJD. Neither that token nor the digest
is a FITS checksum. CAOM cannot detect byte replacements which leave all
selected fields unchanged. This inventory omits products available only
through a secondary product listing.

## Recovery and limits

The adapter leases a cursor for 90 seconds, releases SQLite before network
I/O and checks the token at commit. A page is bounded to 500 rows and 1 MiB.
A scan permits up to 2,000 filtered rows. A store-wide request spacing
defaults to 2 seconds. If a shared budget is supplied, request admission
also uses its nonblocking reservation and response bytes are paced.
HTTP retry delays apply across these inventory cursors and are capped at
one week. Local exponential retry increases from 30 seconds to six hours.
The reader checks time between chunks and limits socket inactivity.
It cannot interrupt arbitrary OS stalls.

A transport interruption preserves completed pages. After ten minutes of
inactivity or a change of page geometry, restart at page one. A changed
row count between pages, duplicated observation, malformed reply or
corrupt staged digest invalidates that attempt. Prior published history
remains accessible. At the terminal page, store immutable metadata
versions, a sorted digest manifest and a history transition atomically
with cursor advancement. Unchanged scans update success time without new
history. Full reconciliation starts again at the configured interval.
An unchanged row count does not guarantee snapshot isolation at MAST.
Concurrent changes may escape detection until a later reconciliation.
Elapsed time limits and response checks may need revision for new product
types or slower links.

## Measured check

On 2026-12-19 UTC a scratch store reconciled **one** existing control,
TIC 100100827, in six pages of at most four rows. The first HTTP reply was
saved during schema inspection and reused as page one. The adapter fetched
pages two through six with the shared request and byte budget enabled.
Reopening the store between pages exposed zero products until the last
page. Of 22 group IDs, ten were eligible, eight were fast-cadence products
and four were DV time series. Sectors 2, 3, 29, 30, 69, 96, 103, 104, 105
and 106 published under snapshot
`967f1357bedbf5bb627c7f19519308be32333142b48c555091e2b1dc4f05bbc2`.
Offline replay of the same replies, with a verified backup and restore after
page three, reached that same digest and produced zero jobs. No photometry
was acquired. The metadata may change on future queries.

Run the offline checks with
`.venv/bin/python -m pytest -q tests/test_inventory.py`. They use artificial
responses and temporary SQLite stores. A real archive withdrawal or release
change was not observed during this short check.

All 24 offline tests passed on 2026-12-19 UTC. They include a forced
transaction abort during publication, stale-worker races, rate deferral,
cursor continuation and replay, release changes, withdrawal, corrupt
storage and malformed replies. Ruff passed for the inventory and tests.
