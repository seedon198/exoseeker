# Transit Least Squares on the four return visits

**Bounded development comparison · 2026-12-19 UTC.** The
[return controls](return_visit.md) have already been analyzed with BLS.
Apply the unchanged [TLS benchmark](tls.md) to precisely WASP-18 Sector 29,
WASP-18 Sectors 29 and 30 together, WASP-4 Sector 28 and TIC 9054370
Sector 29. Use the [pinned inputs](../experiments/tls/returns.py) and
existing grid, templates, tolerances, sample counting and ascending
single-thread search. Retain every strongest peak, alias, disagreement
and warning. Validate the four outputs with the application's attachment
command on a private copy. No new observations or tuning. Shared samples,
a reused sector and preselected hosts preclude independent confirmation
or population inference.

## Observed outcomes

Protocol and code commit `b94bc41` preceded execution. Four one-thread
searches completed on 2026-12-19 at 23:55:09 UTC on macOS arm64 using
Python 3.12.13 and TLS 2.3.0. Three search results passed the original
planet-control tolerances on two known hosts. The fourth recovered the
same **half-period alias** as BLS for the catalogued eclipsing binary.
Catalog knowledge supplies the exclusion. TLS alone did not identify the
source of the signal.

| Control and sectors | BLS period (d) | TLS period (d) | TLS − BLS (s) | TLS duration (h) | Depth (%) | SDE | Sampled windows | Search (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| WASP-18 b, 29 | 0.94142427 | 0.94147430 | +4.32 | 2.125 | 1.093 | 43.78 | 21 | 7.18 |
| WASP-18 b, 29 + 30 | 0.94145156 | 0.94142566 | −2.24 | 2.083 | 1.106 | 64.37 | 47 | 7.86 |
| WASP-4 b, 28 | 1.33813686 | 1.33832574 | +16.32 | 1.924 | 2.624 | 26.71 | 15 | 1.95 |
| TIC 9054370, 29 | 1.59502839 | 1.59513552 | +9.26 | 1.846 | 3.326 | 44.38 | 12 | 1.91 |

The binary's signal detection efficiency (SDE) exceeded both single-sector
planet controls. No SDE cutoff or probability follows. The actual trial
grids contained 8,997, 20,181, 8,720 and 9,169 periods respectively.
WASP-4's 23.29-day baseline limited its grid to 7.764 days within the
requested 0.5–8 day range. No TLS warnings were recorded. Elapsed times
exclude FITS and checksum validation and total 18.90 s. The two WASP-18
runs reuse Sector 29. Algorithm agreement on one light curve cannot
demonstrate sensitivity on independent systems.

## Offline replay

Use a trusted, quiescent snapshot or private restore with the exact
four completed reports and matching byte objects. The script refuses an
existing WAL. The SQLite connection assumes immutability. Never point
it at a changing database. Use the existing [locked TLS environment](tls.md)
from the repository root. The measured invocation had a 240-second shell
CPU allowance.

```sh
root=/path/to/private-snapshot
(
  ulimit -t 240
  export PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1
  export VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1
  export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
  export NUMBA_CACHE_DIR="$(mktemp -d)"
  experiments/tls/.venv/bin/python -m experiments.tls.returns --root "$root"
)
EXOSEEKER_RETURN_STORE="$root" EXOSEEKER_RETURN_TLS=results/returns_tls \
  .venv/bin/python -m pytest -q tests/test_return_tls.py tests/test_tls_benchmark.py
```

Each file in `results/returns_tls/` is named by full SHA-256. The runner
checks raw [FITS inputs](../src/exoseeker/returns.json), host reference,
combined samples and BLS comparison hashes. It records the checked source
and lock digests, library versions, fitted values, actual grid bounds
and warnings. Preserve the JSON records with the snapshot. A second
invocation matched and reused all four records. This checks restart
behavior. No second full search or cross-platform replay was performed.

Eight tests passed with the real-data opt-in. Two successive invocations
of `.venv/bin/python -m exoseeker.cli --root /path/to/private-restore attach-tls results/returns_tls/*.json`
on a separate scratch copy reported consistent period and timing for
each run. Both passed store verification and left 18 measurements in
seven groups including earlier controls. No original or operational
store was changed by this rehearsal.
