<h1 align="center">
  <img src="docs/brand/exoseeker.svg" width="100%" alt="ExoSeeker Observatory">
</h1>

<p align="center">
  <a href="docs/README.md"><b>Documentation</b></a> &nbsp; · &nbsp;
  <a href="docs/gallery.md">Screenshot gallery</a> &nbsp; · &nbsp;
  <a href="docs/visual-methods.md">Methods</a> &nbsp; · &nbsp;
  <a href="https://github.com/seedon198/exoseeker/releases">Releases</a> &nbsp; · &nbsp;
  <a href="https://github.com/seedon198/exoseeker/discussions">Discussions</a> &nbsp; · &nbsp;
  <a href="#crediting-exoseeker">Cite</a> &nbsp; · &nbsp;
  <a href="LICENSE.md">License</a>
</p>

ExoSeeker searches NASA TESS light curves for repeating dips in starlight.
It runs locally, records each processing step and lets you inspect a signal
from the original photometry through catalog checks and model residuals.

**Current scope • TESS validation.** The worker accepts a fixed set of known
planet and eclipsing-binary controls. The experiments measure where the
methods succeed and fail. No new planet is claimed.

[![WASP-18 b in TESS Sectors 29 and 30, showing the folded transit, measured depth and individual event selector](docs/screenshots/overview.png)](docs/gallery.md#signal-explorer)

*WASP-18 b across two sectors.* The explorer aligns observations from
different orbits around the predicted transit centre. Select a tick beneath
the plot to inspect one event. [Explore all 15 screenshots →](docs/gallery.md)

## Run the first five controls

Start in a **fresh checkout** with Python 3.12 and [uv](https://docs.astral.sh/uv/getting-started/installation/).
Review the [packaging advisories](docs/advisories.md) and
[isolated runtime option](docs/installation.md#isolated-operations-environment)
before using the historical research lock. The examples use a POSIX shell.

```sh
uv sync --locked --no-editable --reinstall-package exoseeker
.venv/bin/exoseeker validate
.venv/bin/exoseeker verify
.venv/bin/exoseeker export results/validation
```

The first run downloads about 10 MB of pinned public observations for four
stars. Extract a ZIP from `results/validation/` and open `report.html`
beside its diagnostic image. You can inspect these reports offline.
Later sectors, model fits and separate experiments in the gallery require
[additional inputs](docs/README.md#follow-the-evidence).

<details>
<summary><b>Optional local dashboard and background worker</b></summary>

To start the two processes on a fresh installation, run

```sh
.venv/bin/exoseeker start --port 8766 --backup-dir "$PWD/backups"
```

Open [the local dashboard](http://127.0.0.1:8766/). Use **⌘K** or **Ctrl+K**
to find a target, sector or workspace. Closing the page leaves the worker
running. Check its status and stop both processes with the commands below.

```sh
.venv/bin/exoseeker status
.venv/bin/exoseeker stop
```

The worker uses SQLite checkpoints and verified files. It needs no paid
cloud service, LLM, API key or GPU. Keep an independent backup on another
disk. See [installation](docs/installation.md), [service management](docs/services.md)
and [recovery](docs/recovery.md) before upgrading an existing store.

</details>

## How the search works

A strong periodic signal can have more than one explanation. In the binary
TIC 9054370, [two search methods](docs/tls.md) found a period near 1.595 days.
The catalogued orbit takes about 3.190 days. Folding at the shorter period
puts alternating eclipses on top of one another.

<p align="center">
  <a href="docs/diagrams/transit-pipeline.svg"><img src="docs/diagrams/transit-pipeline.svg" width="49%" alt="Worker steps from verified TESS photometry to a period search and inspection of the half-period binary alias"></a>
  <a href="docs/diagrams/injection-recovery.svg"><img src="docs/diagrams/injection-recovery.svg" width="49%" alt="Separate experiment comparing masked transits and phase-template subtraction against 640 injections and independent transformed controls"></a>
</p>

The [worker](docs/scientific_methods.md) tests observed light curves.
The [injection study](docs/calibration.md) adds known synthetic transits to
real photometry before detrending. Subtraction recovered more injections
than masking, but it also triggered more often on transformed controls.
A sensitivity gain at matched trigger rates remains unproven.
[Read the methods and denominators →](docs/visual-methods.md)

## Inspect the evidence

### Where does the period come from?

![Box Least Squares power against trial period for WASP-18 b, with the refined period marked](docs/screenshots/period.png)

The highest peak in this [return visit](docs/return_visit.md) is near
0.94145 days. The other peaks make it worth checking harmonics and
individual events before interpreting the period.

<details>
<summary><b>Compare an individual event, a physical transit model and the residuals</b></summary>

**WASP-4 b · Sector 28.** The highlighted tick selects event 14 of 15.

![A single observed WASP-4 b transit and its fitted box](docs/screenshots/event.png)

**WASP-18 b · Sectors 29 and 30.** The optional
[physical fit](docs/returns_fit.md) uses a separate local normalization.
The second panel shows what the model leaves unexplained.

![Binned photometry overlaid with the BATMAN transit model](docs/screenshots/fit.png)

![Residuals in parts per million around the fitted transit](docs/screenshots/residual.png)

</details>

### Which star lost light?

<p align="center">
  <img src="docs/screenshots/pixels.png" width="640" alt="Primary and secondary eclipse difference images for TIC 9054370 with Gaia positions">
</p>

Amber pixels show where flux fell during the eclipses of TIC 9054370.
Rings mark projected Gaia positions. The green ring marks the provisional
host. [This pixel test](docs/pixels.md) leaves nearby sources unresolved.

### What happens when a signal is reviewed?

![Scientific Submission Centre with a catalog conflict, private journal and locked external milestones](docs/screenshots/submissions.png)

The [Scientific Submission Centre](docs/dashboard.md#scientific-submission-centre)
keeps the conflicting catalog labels visible beside the known-signal
recovery. It records local decisions and prepares [printable drafts](docs/dossier.md)
with checksums. Private notes stay out of the download. External
submission and automatic confirmation are disabled.

<details>
<summary><b>Browse validation studies, related detections and mobile review</b></summary>

**Pilot • 12 controls.** Six planetary ephemerides matched. Four of six
binaries matched and raised warnings. [Two binary exceptions](docs/pilot_diagnostics.md)
remain in the record.

![Planet and binary outcomes for all twelve pilot controls](docs/screenshots/pilot.png)

**Paired experiment • 80 injections.** This small [grid study](docs/paired_trials.md)
preceded the separate 640-injection calibration in the diagram.

![Synthetic recovery by period and radius ratio across two detrending strategies](docs/screenshots/paired.png)

**Signal groups.** Review possible aliases across sectors and algorithms
without losing the original detections.

![Grouped signals and timing conflicts](docs/screenshots/signals.png)

**Mobile review**

<img src="docs/screenshots/mobile.png" width="390" alt="The same control explorer on a narrow screen">

</details>

## Crediting ExoSeeker

The [ExoSeeker Attribution License 1.0](LICENSE.md) allows use, modification
and redistribution. **Credit ExoSeeker or its author in each public report
of a result obtained with the tool**, including results from modified or
renamed versions. Researchers keep credit for their findings. Here is an
example using the validation data.

> We recovered the transit signal of WASP-18 b in TESS sectors 29 and 30
> using ExoSeeker Observatory v0.2.0.

For reproducibility, include the version or commit you used and cite the
original observations and catalogs separately. GitHub can format the
[software citation](CITATION.cff) as APA or BibTeX.

## Documentation and community

| I want to… | Start here |
| --- | --- |
| Reproduce a result | [Documentation](docs/README.md) · [Methods](docs/scientific_methods.md) · [Recorded tests](docs/implementation_status.md) |
| Explore other search designs | [TOI-270 multi-planet search](docs/multi.md) · [TOI-2180 b single transit](docs/single.md) · [False positives](docs/blind_vetting.md) |
| Evaluate a research question | [Feasibility](research/feasibility_report.md) · [Literature](research/literature_review.md) · [Catalog coverage](research/catalog_coverage.md) |
| Operate the observatory | [Architecture](docs/architecture.md) · [Operations](docs/operations.md) · [Readiness](docs/readiness.md) · [Known limitations](docs/known_issues.md) |
| Follow development | [Prioritized work](docs/next_steps.md#github-handoff) · [Project board](https://github.com/users/seedon198/projects/1) · [Release history](CHANGELOG.md) · [Issues](https://github.com/seedon198/exoseeker/issues) · [Discussions](https://github.com/seedon198/exoseeker/discussions) |
| Contribute safely | [Contribution guide](CONTRIBUTING.md) · [Report an issue](https://github.com/seedon198/exoseeker/issues/new/choose) · [Security policy](SECURITY.md) · [Dependency licences](docs/dependencies.md) |

Keep raw observations, local journals, databases, recovery kits and private
exports off GitHub. A wider search requires independent validation, a
versioned campaign and explicit owner approval.
