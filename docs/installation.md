# Local installation

Tested on macOS 26.7.2 arm64 with uv and CPython 3.12.13. Use a normal
account, a local filesystem and a dedicated checkout. The development Mac
has existing [worker and dashboard definitions](services.md). Both
services were stopped on 2026-12-20 UTC. For any existing deployment,
check `.venv/bin/exoseeker status` before making changes. Skip installation
on a running store.

## Fresh checkout

With [uv](https://docs.astral.sh/uv/getting-started/installation/) installed,
run from the repository root.

```sh
uv sync --locked --no-editable --reinstall-package exoseeker
.venv/bin/exoseeker validate
.venv/bin/exoseeker verify
.venv/bin/exoseeker export results/validation
```

The first command installs the project and locked dependencies. Hidden
.pth files made editable imports unreliable on the development Mac. Plain
`uv run` can replace the installed package. Use the .venv executables
directly. The Python minor is pinned in .python-version. Use uv's
`--python 3.12.13` option for the measured interpreter patch.

Validation creates `data/` under the current working directory and
downloads five pinned public controls (about 10 MB total) on first use.
No keys, paid storage, GPU or external AI are needed. A first plot may
require a slow one-time font cache build. Validation exits nonzero for
incomplete jobs and resource pauses. Check scientific outcomes separately.
The [pilot](benchmark_pilot.md), [paired experiment](paired_trials.md),
[calibration](calibration.md) and [supplements](../README.md) have their own
prerequisites. The five-run command does not execute them automatically.

## Tests and startup

```sh
.venv/bin/python -m pytest -q
EXOSEEKER_TEST_DATA=/path/to/isolated-restore .venv/bin/python -m pytest -q
.venv/bin/ruff check .
```

The first command skips optional real-data cases with no input variables
set. The second expects an [isolated restore](recovery.md) of the canonical
development store, including TLS and other supplements used by the tests.
Additional tests use `EXOSEEKER_PILOT=results/pilot`,
`EXOSEEKER_PAIRED=results/paired`, `EXOSEEKER_MULTI=results/multi`,
`EXOSEEKER_SINGLE=results/single` and `EXOSEEKER_VARIABLE=results/variable`
when those studies are available. The instrumental evidence check uses
`EXOSEEKER_TEST_DATA` and the original files under `results/instrumental`.
Run fault-injection tests on disposable copies. For a standalone view on
an unused port run
`.venv/bin/exoseeker dashboard --port 8766`. For detached startup and
[manager installation](services.md), choose one launch method per store.
Package installation alone leaves login settings unchanged.

## Upgrade an existing deployment

1. Record the source revision, environment, absolute data and backup paths,
   service options and last checkpoint. Retain the matching experiment
   source. A changed recipe can block recovery of an active calibration.
2. Pause processing and allow the active stage and experiment pair to finish.
   Stop both services with the [correct manager](services.md). Confirm the
   worker has exited. Preserve a [verified snapshot](recovery.md) made using
   the previous version before switching environments.
3. Run the locked install command above with the services stopped. Run
   `.venv/bin/exoseeker migrate` and `.venv/bin/exoseeker verify` on the
   intended root. Use `--root /absolute/path` before the command if needed.
   Opening a store already applies pending migrations. Never start an older
   worker against a newer schema.
4. Restart with the prior manager and configuration. Check counts, latest
   checkpoint, review history, imported studies and active calibration
   status. Use `.venv/bin/exoseeker resume` when ready. Independent study
   pauses survive this command. See [operations](operations.md).

## Isolated operations environment

The historical project locks setuptools 80.10.2. Review the
[packaging advisories](advisories.md) before use. A separate
[staging command](../scripts/stage_runtime.py) builds a worker and
dashboard with setuptools 84.1.0. Use Python 3.12, Git, uv and a
trusted committed checkout. Pick a fresh directory outside the checkout
and any live store. Stage and test it on a verified private snapshot.

```sh
stage="$(mktemp -d)/worker"
.venv/bin/python -m scripts.stage_runtime "$stage" --offline
"$stage/.venv/bin/exoseeker" --root "$stage/data" restore /absolute/path/to/SNAPSHOT
"$stage/.venv/bin/exoseeker" --root "$stage/data" verify
"$stage/.venv/bin/exoseeker" --root "$stage/data" status
```

Omit `--offline` if the new wheel is missing from the uv cache.
The script exports the committed application, configuration and
advisory checker. It checks the original lock digest, uses the
[resolved package record](../config/runtime-setuptools.toml), requires
the entire projected lock digest to match and installs a non-editable
package with no development group. It then checks dependency consistency
and inventories installed runtime versions. Only successful staging
writes `STAGED.json`. If staging fails, keep the failed tree for
diagnosis and try a new directory. No existing installation is replaced.
This rehearsal starts no services and requests no archive access.
Only use trusted backup sources. Retain the original checkout for
scientific replay. Do not resume frozen experiment writers in this
environment. A live service upgrade needs a separate maintenance window,
an intact rollback path and a new stability interval after restart.
