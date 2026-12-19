# TESS control signal groups

A group links compatible measurements of a periodic dip on one TIC.
A group can represent an eclipsing binary, a known planet, an alias or an
artifact. It establishes neither the physical source nor novelty. It never
promotes a detection to a discovery queue. These results use the
[pinned control observations](scientific_methods.md), the [TLS comparison](tls.md)
and the [dated catalog checks](catalogs.md). Agreement on shared cadences
cannot provide independent validation.

## Operational use

After a control run, use `.venv/bin/exoseeker associate` to index remaining
completed evidence. The worker checks at startup and after report generation.
`.venv/bin/exoseeker status` and the local dashboard's `/api/status` expose
the `signals` field. Reading a summary makes no assignments. Source errors
are reported after processing all pending entries. Each valid source commits
separately. Correct the damaged source from a trusted backup and rerun
`associate` to resume. Preserve the previous store before migration.

[Schema 6](../src/exoseeker/006.sql) keeps detections, their original reports
and source hashes, pairwise comparisons, stable group IDs, actions and
membership history. A detection fingerprint covers TIC, algorithm, actual
combined-curve digest, sectors, measured parameters, sampled windows and
flags. A fresh reference comparison for identical measurements attaches
another origin to the existing detection. The original report and human
reviews stay intact. The group ID derives from the first detection and
persists as later evidence arrives. Independent rebuilds in different
arrival orders may assign different IDs. Preserve the database across moves.

## Association rule

[control-overlap-v1](../src/exoseeker/associations.py) is an engineering rule
for this development set. Thresholds have no measured error probabilities.

1. Require the same TIC, pinned development manifest, source and combined
   curve digests, and correct sectors. For each measurement, recompute
   predicted midpoints with at least three observed samples inside the
   fitted width. The count must match the stored detector result. Times
   use BTJD, computed as BJD TDB minus 2,457,000. No gaps are filled.
2. Require the longer period divided by the shorter to be at most 1.002,
   consistent with the scale of the [original control comparison](../src/exoseeker/evidence.py).
   Require at least three one-to-one sampled midpoint pairs separated by
   at most half the shorter fitted width. In both directions, every sampled
   midpoint must be within that tolerance of the other linear ephemeris
   across the entire baseline. This last condition rejects cumulative drift
   even when the initial windows agree. It can miss real timing variations.
   The timing tolerances are geometric. No calibrated period or epoch
   errors exist here. TLS peak width is not a confidence interval.
3. Keep durations and depths differing by more than a factor of two
   separate for review. Period ratios close to 4/3, 3/2, 2, 3 or 4 at the
   same fractional tolerance are possible harmonics. They never suffice for
   automatic association. Save common windows, period ratio, maximum timing
   difference and the applied tolerance, including incomplete matches.
4. Join a group only if every member matches and no other group contains
   a matching detection. Never bridge two groups by transitivity. Disjoint
   windows and ambiguous cases remain separate. All same-host pair tests
   are saved, including disagreements within a manual merge. Pair count
   grows quadratically per host. Benchmark before larger campaigns.

## Human decisions and priority

Authorized local review requests use the same browser origin and
`X-ExoSeeker: review` header as the other dashboard actions. For a split,
POST `/api/groups/split` with the current `revision`, `group`, a nonempty
proper subset of detection IDs as `detections`, and `reason`. For a merge
use `/api/groups/merge`, the surviving `group` and the other group as
`retire`. Both require a documented reason. Refresh after a 409 response.
Never edit membership tables manually.

The latest move assigns each detection. Triggers block edits to existing
actions and membership rows. Each move appends the source, destination,
affected detections, reason and UTC Unix time in one transaction. Splitting
out the exact set from a previous merge reactivates its retired ID when
available. A merge can reverse a split. No history is erased. Reasons are
private to the local store, status view and backups. Protect these files.

Priorities order human inspection. High indicates a catalog conflict or
alias, ambiguous cross-group comparison or a discordant manual grouping.
Medium flags incomplete catalog checks, a single algorithm, few sampled
events or BLS diagnostic flags. Routine means no listed issue triggered.
Ties sort by TIC and group ID. Catalog assessments attach to their BLS
runs. They cannot classify a separate TLS-only peak. An updated catalog
can change the reasons without changing the group or rerunning a search.
These tiers give no probability of a planet or independent discovery.

## Measured verification · 2026-12-19 UTC

A scratch restore of the 17:50:42 UTC backup yielded ten detections
(five per algorithm), nine same-host comparisons and four groups. All
nine comparisons met the geometric rule. A second pass added zero
detections and zero links. The search attempt count stayed unchanged.

| TIC | Sectors | Measurements | Shared sampled windows per pair | Largest timing offset (min) | Priority and reason |
| --- | --- | ---: | ---: | ---: | --- |
| 9054370 | 2 | 2 | 16 | 1.62 | High, binary half-period alias and odd/even mismatch |
| 100100827 | 2 and 2+3 | 4 | 28–48 | 2.59 | High, conflicting catalog labels |
| 8989778 | 2 | 2 | 43 | 22.79 | Medium, deep and half-phase eclipses |
| 402026209 | 2 | 2 | 18 | 1.11 | Routine, no listed issue |

All 20 [targeted tests](../tests/test_associations.py) passed with the
offline real-data case enabled and one existing Starlette HTTPX warning.
The first integrated snapshot attempt exposed an unbound schema version
variable in the verification hook. After fixing the hook, a split was
preserved through backup and restore. Deliberately altered pair kinds and
detection records were detected on private copies. Tests also exercise
harmonics, drift, ambiguous chains, manual reversal, stale revisions,
origin enforcement, malformed source isolation and unchanged membership
after reindexing. No scientific acceptance rate follows from these tests.

Run `EXOSEEKER_TEST_DATA=data .venv/bin/python -m pytest -q tests/test_associations.py`
against a canonical store with five TLS attachments for the real-data
case. The integration fixture opens its source read-only and copies
objects into temporary storage. No large discovery campaign was exercised.
