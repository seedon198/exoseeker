# Local installation

Tested on macOS 26.7.2 arm64 with uv and CPython 3.12.13. Use a normal
account, local filesystem and a dedicated checkout. From the repository root
with [uv](https://docs.astral.sh/uv/getting-started/installation/) installed, run

```sh
uv sync --locked --no-editable --reinstall-package exoseeker
.venv/bin/exoseeker validate
.venv/bin/exoseeker verify
.venv/bin/exoseeker export results/validation
```

For an upgrade, stop the local pair with `.venv/bin/exoseeker stop` or stop
the managed services before running these commands. Preserve a verified
snapshot made with the previous version.

The first command installs the project and locked dependencies. Repeat after
code changes with workers stopped. On this Mac hidden .pth files made editable
imports unreliable. Plain uv run can silently replace the installed package.
Use the .venv executables directly. Never change environments under a worker.
The Python minor is fixed in .python-version, the exact interpreter used is
recorded in the database. Use uv's --python 3.12.13 option for that patch.

Validation creates data/ under the current working directory. It downloads
only five pinned public files (about 10 MB total) on first use. No keys,
paid storage, GPU or external AI needed. A first plot may require a slow
one-time font cache build. Validate exits nonzero for incomplete jobs and
resource pauses. A successful process exit indicates completed computation.
Check the scientific outcomes separately.

```sh
.venv/bin/python -m pytest -q
EXOSEEKER_TEST_DATA=data .venv/bin/python -m pytest -q
.venv/bin/ruff check .
.venv/bin/exoseeker dashboard --port 8766
```

The first test command skips checks requiring local data. The second expects
a completed canonical validation store and uses temporary copies for fault
injection. No archive access in the tests. The last command starts the
[local review UI](dashboard.md) in the foreground. See [operations](operations.md)
and [services](services.md) for the independent worker. No login item is
installed by package installation.
