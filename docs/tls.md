# Transit Least Squares on the TESS development controls

**2026-12-19 UTC.** TLS recovered the two known planets in three searches.
Both binaries also produced strong peaks, including the same half-period
alias as BLS for TIC 9054370. Its TLS signal detection efficiency (SDE)
exceeded that of WASP-4 b. A large SDE alone cannot classify a planet.

## Reproduce locally

Complete the [standard control run](installation.md) first. Then, from the
repository root, install the [isolated environment](../experiments/tls/uv.lock)
and run the [experiment](../experiments/tls/benchmark.py).

```sh
uv sync --project experiments/tls --locked --no-editable
PYTHONPATH=src experiments/tls/.venv/bin/python -m experiments.tls.benchmark
.venv/bin/python -m pytest -q tests/test_tls_benchmark.py
```

Use `--root PATH` on the benchmark to select another ExoSeeker store.
The benchmark opens SQLite read-only. It checks the allowlisted TICs,
fields from each completed run manifest, individual FITS hashes and
headers, combined NPZ checksum and BLS comparison checksum. It uses
the actual time, flux and uncertainty arrays passed to BLS. It verifies
TLS retained the same flux and time samples. No archive requests,
new observations or injections are involved.

Each result is a content-addressed UTF-8 JSON file in `results/tls/`.
It contains the original run ID, named products, SHA-256 values, reference,
settings, source and dependency hashes, statistics, warnings, elapsed time
and UTC completion. Preserve the files outside Git. A partial run restarts
at the next missing case when the recipe matches. Corruption fails closed.
The standalone program only writes experiment files. The standard BLS
search and reference rules are unchanged. To attach these records to the
matching persisted controls after installing the current application, run
`.venv/bin/exoseeker attach-tls results/tls/*.json`. The attachment compares
periods and predicted transit times on the same samples. All five peaks
satisfied the [timing comparison](../src/exoseeker/evidence.py), including
the two EB controls. This diagnostic cannot distinguish false positives.

## Design and interpretation

[Hippke & Heller (2019)](https://doi.org/10.1051/0004-6361/201834672)
describe TLS templates that model ingress, egress and stellar limb darkening.
This experiment uses [TLS 2.3.0](https://pypi.org/project/transitleastsquares/2.3.0/)
released 2026-11-12, with the standard template search on the [existing
detrended samples](scientific_methods.md). The GP option was off. Both
sources accessed 2026-12-19. The pinned release's grid.py, validate.py,
main.py and stats.py define the following implementation details.

* CPU backend fused-pl, one thread, ascending period traversal in place of
  the release's shuffled order. No random sampling. Period range 0.5–8 d,
  oversampling factor 10, minimum three transits, trial depth floor 10 ppm,
  duration grid ratio 1.1 and median SDE detrending. Each single sector had
  10,328 or 10,329 trial periods. The joint search had 19,637.
* TLS imposes a short-period grid cutoff of
  2π√((3R)³/(GM)). A nominal 1 solar mass and 0.8 solar radius yield
  0.43049 d before clipping to the requested band. The solar defaults
  yield 0.60162 d, which would omit part of BLS's domain. These are grid
  settings only. The broader duration bounds use 0.1–2 solar masses and
  0.13–3.5 solar radii. The fixed quadratic limb darkening coefficients
  [0.4804, 0.1867] are a template assumption for all four hosts.
* Record the highest TLS power. Convert the reported minimum relative
  flux to percent depth by 100 × (1 − level), BTJD to BJD TDB by adding
  2457000 and duration in days to hours. Count distinct predicted windows
  with ≥3 samples. Apply the same [development reference tolerances](scientific_methods.md)
  used for BLS. Keep half-period aliases separate from exact matches.
* The JSON field period_uncertainty_d records the half-width at half
  maximum of the peak when finite. It is a periodogram width with no
  calibrated coverage. SDE is a search statistic. We did not calibrate a
  global false-alarm probability or optimize a cut on these selected hosts.

## Measured results

ΔP is TLS minus BLS in seconds. Times measure the TLS search including
first-use compilation when applicable, excluding package imports and FITS
checks. Wall times include other concurrent local workloads.

| Control | Sectors | BLS P (d) | TLS P (d) | ΔP (s) | TLS width (h) | Depth (%) | SDE | Windows | Time (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| WASP-18 b | 2 | 0.94143509 | 0.94142621 | −0.77 | 2.096 | 1.087 | 46.50 | 28 | 40.69 |
| WASP-18 b | 2 + 3 | 0.94144949 | 0.94139965 | −4.31 | 2.101 | 1.090 | 64.14 | 48 | 33.41 |
| WASP-4 b | 2 | 1.33817988 | 1.33812479 | −4.76 | 1.887 | 2.661 | 31.90 | 18 | 17.96 |
| TIC 9054370 | 2 | 1.59494315 | 1.59499181 | +4.20 | 2.018 | 3.239 | 44.63 | 16 | 10.68 |
| TIC 8989778 | 2 | 0.61324003 | 0.61277084 | −40.54 | 1.754 | 19.387 | 14.94 | 43 | 9.24 |

For TIC 8989778, TLS warned that mean flux was 0.97683. The input was
retained without post hoc renormalization. Its fitted depth is especially
sensitive to baseline assumptions. Both EB exclusions use prior catalog
knowledge. No independent astrophysical validation follows. The planet
period errors from the pinned ephemerides are −2.25, −4.54 and −9.25 s
in table order. All three pass the loose development rule. Their BLS
periods are closer to the reference, but their TLS durations are closer.
Two large planets on shared data cannot settle sensitivity or superiority.

## Verification and next steps

On macOS arm64, M2, Python 3.12.13, four unit tests passed on the root
environment. The isolated run completed five real searches. A subsequent
invocation verified and reused all five. A deliberate in-memory replay of
WASP-18 sector 2 took 4.49 s after compilation and reproduced the serialized
signal, comparison, grid, warnings and provenance fields exactly. Repeatability
on other platforms is untested. The optional wheels add TLS (MIT), Numba
(BSD), llvmlite (BSD-2-Clause and Apache-2.0 with LLVM exception) and tqdm
(MPL-2.0 and MIT), according to installed metadata.

Freeze host partitions and measure recovery and false triggers jointly on
unseen targets before considering an operational TLS stage. Agreement on
shared data provides an algorithm cross-check only.
