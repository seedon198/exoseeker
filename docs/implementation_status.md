# Implementation status

2026-12-19 UTC. Empty directory initialized as a Git repository. macOS 26.7.2
arm64, M2 (8 CPU and 8 integrated GPU cores), 8 GiB RAM, approximately 81 GiB
free initially. uv installed CPython 3.12 dependencies. MAST, STScI TESS, NASA
Exoplanet Archive, ExoFOP, ESA Gaia and ADS landing requests followed redirects
to HTTP 200. Landing pages alone do not verify API access. Phase 0 review and
bounded validation in progress. No discovery enabled.

## First real recovery

Five pinned SPOC files downloaded from MAST. SQLite recorded 32 completed
sector-2 stages, then eight additional stages for the two-sector WASP-18 run.
All 40 artifacts verified. The first joint report attempt failed when an
editable environment rebuild removed the installed module. After restoring
a non-editable install the retry completed only the report. A SQLite online
backup with the 40 artifacts passed internal integrity checks. The development
worker stopped after the bounded run. No unattended service enabled.

## Research and validation milestone

The targeted Phase 0 review and archive probes are recorded under research/.
The preliminary decision is validation only. Five synthetic injections into
two real sectors were replayed with identical trial hashes. One of five
met the full recovery rule in both search arms. [Full trial record](../experiments/README.md).

## Persistence and reconciliation milestone

Schema 2 adds per-control CAOM inventory and refresh state. Four live CAOM
requests returned 5, 8, 22 and 17 records for TIC 8989778, 9054370, 100100827
and 402026209. Only five files matched the pinned public products. No broader
target acquisition enabled. Initial suite with local real observations passed
13 tests, including subprocess interruption and recovery. Service definitions
are opt-in. No login services installed.
