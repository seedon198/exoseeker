# Environment and license review

Local wheel metadata inspected 2026-12-19. Exact versions, sources and hashes
are in [uv.lock](../uv.lock). Dependency licenses and bundled native notices
must accompany any redistribution as applicable. See the root
[license notice](../LICENSE.md) for the status of the original work
and the separate terms for third-party materials.

The dashboard bundles Latin subsets of Archivo and IBM Plex Mono under
the SIL Open Font License 1.1. Preserve both licenses with the files.
See [font sources and checksums](font_sources.md).

| Direct dependency | Observed version | License metadata or bundled terms |
| --- | --- | --- |
| NumPy | 2.5.5 | BSD-3-Clause, 0BSD, MIT, Zlib, CC0-1.0 |
| SciPy | 1.18.1 | BSD terms and bundled notices |
| Astropy | 8.0.3 | BSD-3-Clause |
| Matplotlib | 3.11.2 | Matplotlib license agreement |
| requests | 2.34.2 | Apache-2.0 |
| batman-package | 2.5.3 | GNU GPLv3, injections and development fits |
| setuptools | 80.10.2 | MIT |
| psutil | 7.2.2 | BSD-3-Clause |
| FastAPI | 0.168.3 | MIT |
| Uvicorn | 0.58.0 | BSD-3-Clause |
| pytest, Ruff, HTTPX | 9.2.0, 0.17.8, 0.29.0 | MIT, MIT, BSD-3-Clause |

Transitive metadata includes certifi MPL-2.0, packaging Apache-2.0 or
BSD-2-Clause, Pillow MIT-CMU, typing_extensions PSF-2.0 and several MIT,
BSD and Apache components. Review bundled wheel licenses and the GPL
dependency before packaging or distribution. This review covers the local
installation. No complete vulnerability audit or release clearance performed.
