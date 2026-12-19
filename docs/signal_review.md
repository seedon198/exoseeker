# Reviewing grouped development signals

On the [local dashboard](dashboard.md), open **Signals**. Each group is a
record of related measurements on a single TIC. It makes no statement
about planetary origin, confidence or novelty. The held-out benchmark
and injection experiments are separate. No review decision can enable a
search or alter the numerical photometry.

## Reading the queue

* The left column lists active groups in review order. The priority gives
  a reason to inspect a control. A catalog conflict, likely catalog alias
  or disagreement across groups raises priority. A binary flag, sparse
  coverage, incomplete catalog check or single-method group can also
  move an item up the queue. The selected group shows the actual reasons.
  Routine groups have no current priority flags.
* Each card describes one BLS or TLS detection, including measured
  period, depth, width and sampled event count. Expand **Detection**
  for the full record identifier, epoch and source-curve digest.
  **Review run** opens that control's original run page. It shows the
  BLS signal and any attached TLS comparison. Measurements derived from
  the same light curve share systematics.
* **Related detections in other groups** appears for nontrivial
  comparisons across groups. It shows shortened detection IDs, shared
  windows, period ratio and timing tolerance. Use **Inspect** to view
  the other group. A harmonic alone does not establish identity. The
  [matching code](../src/exoseeker/associations.py) also checks timing,
  period, depth and duration. The manual editor can override these rules,
  so inspect all detections before using it.

## Revising membership

1. **Split detections** moves a nonempty proper subset out of the
   selected group. At least one measurement must remain. Reversing an
   exact prior merge can reactivate the earlier group ID.
2. **Merge groups** keeps the currently displayed ID and moves every
   detection from the chosen other active group on the same TIC. Its
   old ID remains in history. No option is available for a different host.
3. Record a specific scientific reason, up to 1,000 characters, and
   confirm the change in the browser dialog. The reason and revision
   are part of permanent private history, including backups. **Cancel**
   discards the draft. The periodic dashboard update preserves an open
   editor. Reloading or closing the page discards unsaved changes.
4. If membership has changed since the editor opened, saving is blocked.
   Copy the reason before canceling. Refresh and check **All membership
   changes** before trying again, especially after an uncertain network
   response. The API also checks the revision within the write transaction.
   History includes automatic associations and manual moves in descending
   revision order. Use UTC timestamps, group IDs and the expanded
   detection IDs to trace a change. Corrections append a new action.

## Browser verification · 2026-12-19 UTC

Chrome exercised the panel with the local API and temporary route wiring
on two isolated copies containing four real control groups. The checks
covered retaining an edit on refresh, declining confirmation, a documented
split, cross-group evidence, rendering markup as inert text, a competing
revision from a second client, restoring an earlier ID, a documented
merge and opening the source run. The light layout had no horizontal
page overflow at 375 px. The dark layout was inspected at 1,290 px.
This did not write to the live database. The panel test did not exercise
a physical touch device or other browser engines.
