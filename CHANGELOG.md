# ExoSeeker release history

## 0.2.0 · TESS validation observatory

This first packaged release covers local validation on known stars. It
includes no uncatalogued target search, external submission or claim of
a new discovery.

### Included

- Pinned public TESS observations, FITS checks, sector normalization,
  a weighted Box Least Squares search and reusable SQLite checkpoints.
- A loopback dashboard with folded light curves, event selection,
  catalog comparisons, sector history and optional physical fits.
- A private Scientific Submission Centre with an append-only case
  journal, evidence checks and reproducible draft downloads.
- Separate control experiments for iterative searches, single events,
  injected transits, binary warnings and new observations of known hosts.
- A [documentation index](docs/README.md), [illustrated methods](docs/visual-methods.md)
  and [screenshot gallery](docs/gallery.md).

### Before installing

Use a fresh environment and the [installation guide](docs/installation.md).
The application wheel includes the local interface. It excludes scientific
datasets, operating state, development tools and the experimental scripts.
Use the tagged source checkout and `uv.lock` for research replay. See
the [setuptools advisory record](docs/advisories.md) and
[staged runtime](docs/installation.md#isolated-operations-environment)
before installing. The historical lock retains the affected version.
Verify an independent backup before changing an existing installation.

### Interpretation

Four development hosts and additional selected studies cannot determine a
population discovery rate. The [paired trial](docs/calibration.md) did
not establish a gain at equal trigger rates. [Catalog conflicts](docs/catalogs.md),
[blending](docs/pixels.md) and [operational acceptance](docs/known_issues.md)
remain open. Consult the [validation record](docs/implementation_status.md)
for exact inputs, tests, results and limitations.
