# ExoSeeker Observatory dashboard

Use the [locked installation](installation.md). The start command in the
[README](../README.md) already serves the dashboard. For a standalone view run
`.venv/bin/exoseeker dashboard` and open [the local dashboard](http://127.0.0.1:8765/).
For another store, put `--root /absolute/directory` before `dashboard`.
Keep the server on loopback on a trusted single-user machine. Closing this
view has no effect on an independently started worker.

[Browse 15 screenshots](gallery.md) from the control runs, studies and private review workspace.

## Finding a run

Select the magnifying glass or press **⌘K** on macOS or **Ctrl+K** elsewhere.
Type a workspace name, target, TIC or sector. Try `WASP18 S2 S3` for the
two-sector control. Arrow keys move through matches, Enter opens a result
and Escape closes the picker. On Overview, **Stars searched** opens this
picker. **Observations** clears the run filters, **Jobs completed** opens
System and **Awaiting review** shows unreviewed runs.

The dashboard defaults to pitch black. The sun or moon button switches
themes and saves the choice locally. The orbital artwork is decorative.
The charts and event times come from the selected control. Both
[typefaces](font_sources.md) are served locally.

## Working with validation results

* **Overview** shows pinned TESS control runs. The same star can appear in
  several runs. The observation counter counts completed preprocessing jobs.
  Search the table by target name, TIC or run ID, filter by human review state,
  or select a column header to sort. At widths up to 740 px, use the sort
  menu and direction button above the run cards. Click a target to inspect its signal or
  select **Review** for the full record.
* **Signal explorer** plots phase-folded flux, normalized flux in time order,
  quality-selected SPOC PDCSAP flux in electrons per second, BLS power or
  individual sampled events. The folded view uses hours relative to the
  nearest predicted center, in a window of ±2.3 measured widths limited
  to half a period. The box overlay uses the measured width and depth at
  a normalized baseline of one. The displayed periodogram retains block
  maxima. The ZIP contains the full coarse grid. Hover near points for
  values, drag horizontally to zoom and reset with Escape or the reset
  button. Export the visible plot as PNG or download the scientific ZIP.
* **Sampled events** shows the predicted event centers with available
  samples. Spacing represents elapsed time in BTJD. Taller ticks indicate
  more samples relative to the best-sampled event in this run. A tick does
  not establish a transit. Hover for the time and sample count. Select a
  tick to inspect the event, use the arrows to step through events or
  focus the strip and press Home or End to reach either end.
* **Model** and **Residuals** appear on runs with an attached
  [physical fit](fits.md). The fit uses a separate local normalization.
  The review shows conditional intervals from resampling events.
  The [TIC 9054370 pixel check](pixels.md) adds two maps of missing light
  with projected Gaia positions. Inspect both phases. A bright pixel can
  include unresolved flux from several stars.
* **Review** compares the BLS result with the pinned reference. TLS warnings,
  catalog associations, coverage, centroid offsets and nearby Gaia sources
  appear when present. Read the limitations next to each check. A recovered
  control and a conflicting catalog association can coexist. The history
  belongs to this specific run. Rejections and standalone notes require text.
  Choosing **Unreviewed** reopens the record. Each saved action appends a
  history entry. Research notes stay out of the scientific ZIP. Treat backups
  as private because they include the database. Unsaved drafts last only for
  this page session.
* **System** shows persisted queue and inventory status alongside machine
  measurements. Pause and resume set a preference for the independent worker
  between stages. A stopped worker still needs to be launched separately.
  See [service setup](services.md). Status refreshes every 15 seconds while
  the tab is visible. Times shown as calendar dates use UTC. The theme
  preference is stored in the browser.

## Scientific Submission Centre

Open [Submissions](http://127.0.0.1:8766/#submissions), use the quick
switcher, or choose **Open submission centre** in **Review**. All current
cases are rehearsals on known TESS controls. This workspace has no network
destination for publication or contact. No new planet has been identified.

1. Select a control and sector combination. **Browse cases** lists completed
   runs, most recently annotated first. Check the TIC, sector label and
   short run ID. **Inspect run** opens the matching plots and diagnostics.
2. Filter the [ten evidence checks](submission_checks.md) or expand a row
   for the measurements and limitations. A known-period recovery can coexist
   with a conflicting catalog label. Counts describe individual checks.
   They convey no probability of planetary origin or novelty.
3. Inspect the timing section. The only included illustrations in the tested
   snapshot come from WASP-4 b. The two linear models diverge by hours.
   Obtain a new ephemeris with uncertainties before planning observations.
4. Save a local stage, a reason and an optional citation in the
   [case journal](casebook.md). A useful literature entry identifies the
   host aliases searched, catalog or paper, version or date, period and
   epoch comparison, and unresolved alternatives. References are inert
   text. Private entries persist in the database and backups. Anyone with
   access to this local service can read them. Unsaved entries survive
   switching runs within this tab and disappear on reload or closure.
5. Check the journal before saving after an interruption. If the case changed,
   review the latest evidence and history, choose **Use latest revision**
   and then save. Correct earlier decisions by adding a new entry.
6. **Draft ZIP** generates a [local manuscript and evidence package](dossier.md).
   Verify its checksums after extraction. Print the HTML for a manuscript PDF.
   Save the downloaded ZIP if you need that exact assessment later. Export
   leaves the journal untouched. The ZIP excludes private notes, citations
   entered in the journal and local stage decisions.

External milestones are a guide for future research. None can be selected
as a status. A researcher would need to resolve catalog, literature,
contamination and timing questions, arrange independent review and secure
explicit permission before approaching anyone. Review the current
[ExoFOP criteria](https://exofop.ipac.caltech.edu/tess/candidate_help.php)
and [NASA Exoplanet Archive inclusion criteria](https://exoplanetarchive.ipac.caltech.edu/docs/exoplanet_criteria.html)
before planning any public action. The programmes serve different purposes.
Both pages were checked on 2026-12-20 UTC.

## Optional browser smoke test

The browser check requires a trusted four-host ExoSeeker snapshot containing
the original five completed validation runs. Later visits can also be present.
Use the directory containing manifest.json
and state.sqlite. See [recovery](recovery.md) for the snapshot format.
The check accepts a snapshot path only. It cannot target a running dashboard.
It restores into a fresh private temporary directory, verifies the copied
objects, serves the current source tree on an ephemeral IPv4 loopback port
and uses a fresh headless browser profile. The script starts no worker.
The temporary store, downloads and child server are cleaned up on success
and ordinary test failure. A forced process kill may leave temporary files.

Node.js 20 or newer, npm, an installed Chromium-based Chrome browser and
the project .venv are needed for this test only. Keep the optional Playwright
dependency outside the project and the deployment. From the checkout,
install it once in an isolated directory and supply a snapshot path.

```sh
browser_tools="$(mktemp -d)"
npm install --prefix "$browser_tools" --ignore-scripts --no-audit --no-fund playwright-core@1.66.1
export NODE_PATH="$browser_tools/node_modules"
export CHROME_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
node scripts/check_dashboard.cjs /absolute/path/to/SNAPSHOT
```

Use the actual Chrome executable on your OS. Reuse the same NODE_PATH for
further checks. The script requires no archive connection. It blocks page
requests outside the temporary origin and local browser blobs.

The test checks all run periods against the API, all plot modes, zoom,
PNG export, TIC search, review validation and persistence, inert rendering
of markup in a note, ZIP integrity and note exclusion, both worker settings,
the control case index, filters, tab conflicts, stage persistence, private
draft download and its nested evidence ZIP,
local fonts, both themes, the quick switcher, event navigation, sorting
and page widths of 320, 375, 740, 940 and 1,366 px. It checks TLS, catalog and Gaia
content when present in the snapshot. It checks the settings in SQLite
without running discovery. It cannot certify scientific accuracy, actual
worker response, other browser engines or physical mobile touch behavior.

On 2026-12-19 UTC the script passed on macOS with Node 26.13.1,
playwright-core 1.66.1 and local Chrome using both the 17:14:53 and
17:27:33 UTC control snapshots. Browser checks on a separately restored store also verified
the newer TLS warning and five nearby Gaia rows for each control run.

The 17:50:42 UTC snapshot also passed with both physical fits and the
TIC 9054370 pixel data. The test exercised the model and residual modes
and checked both difference-image canvases for rendered content. Live
visual checks used 1366 px desktop and 390 px mobile viewports. This
checkout uses [port 8766](http://127.0.0.1:8766/) because another HTTP
service shares 8765. The program default remains 8765.

## Grouped controls and studies

The [Signals tab](http://127.0.0.1:8766/#signals) groups BLS and TLS
measurements with shared transit windows. Read the [review guide](signal_review.md)
before splitting or merging. The group priority explains why the signal
needs attention. The controls are already known objects.

[Studies](http://127.0.0.1:8766/#studies) shows a separate calibration
progress counter with pause and resume. Counts advance after a verified
database commit. The worker may finish its current pair before pausing.
A verified final JSON is available after all pairs finish. The pilot and
earlier paired injections retain separate ZIP downloads, denominators
and caveats. The TOI-270 and TOI-2180 b studies include archived figures.
Select a figure to view it at full size. The original FITS bytes, protocols
and measurements are included in those two downloads. These studies do
not increment the original control job counters.

[System](http://127.0.0.1:8766/#system) shows the last 48 hours of worker
samples, recent integrity checks and the last closed sampling window once
available. Two-minute samples may miss shorter outages. **Request backup**
queues a verified snapshot on the worker. Monitor completion, retry time
and the snapshot cap. See [recovery](recovery.md). The dashboard never
selects arbitrary server paths or runs the detector.

The backup indicator updates on the next successful status refresh.
In a 390 px Chrome test on a restored worker the worker wrote and
verified a requested snapshot while the display still read queued.
The following automatic 15-second update displayed the second snapshot.

## Campaign and study views

The [Campaigns workspace](http://127.0.0.1:8766/#campaigns) separates
eligible MAST inventory counts, pinned visits and completed jobs.
Select a completed visit for its control report. Expand the configuration
to see limits, input digests and recent changes. Lifecycle actions require
the displayed revision. A stale edit fails and refreshes the panel.
The [Studies workspace](http://127.0.0.1:8766/#studies) reports the
prospective warning rule against its original criterion. Downloading
the study includes all four calibration and eight evaluation hosts.
The [operations guide](operations.md#later-visit-controls-and-review-requests)
covers asynchronous review requests.
