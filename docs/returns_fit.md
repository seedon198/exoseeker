# Conditional fits to later visits of WASP-18 b and WASP-4 b

## Scope and method · 2026-12-19 UTC

The [offline loader](../experiments/returns_fit.py) reads a closed
validation snapshot. It checks the three completed report IDs, their
combined photometry and BLS comparison digests, the [SPOC product
pins](../src/exoseeker/returns.json), [catalog references](../src/exoseeker/controls.json),
FITS identity, HDU checksums, search configuration, code and lockfile.
It reads SQLite in immutable mode, so use a quiescent copy with the
WAL already checkpointed. The loader refuses a nonempty WAL. It has
no acquisition or scheduling step.

These are additional measurements of two known planets, selected after
successful BLS recovery. We applied the [existing fit](../experiments/physical_fit.py)
unchanged. See [physical assumptions and source references](fits.md).
The nominal two-minute exposure is integrated at seven midpoints.
Local shoulder lines normalize each BLS-selected window of PDCSAP.
The bounded BATMAN fit assumes a circular orbit, a dark companion
and fixed quadratic limb darkening (0.30, 0.20). Each fit samples
whole events with replacement 256 times using seed 20261219.
The Sector 29 data enter both WASP-18 fits, so their errors are
correlated. The study introduces no new independent hosts.

## Measurements

Brackets give the conditional 16th–84th event-bootstrap percentiles.
The epoch lies near each observation midpoint. Period and epoch offsets
use the pinned linear ephemeris. Midpoint offsets wrap by the reference
period. Different catalog epochs, covariance and possible period changes
are outside these bootstrap intervals.

| Quantity | WASP-18 b · S29 | WASP-18 b · S29 + 30 | WASP-4 b · S28 |
| --- | ---: | ---: | ---: |
| Retained / BLS sampled events | 21 / 21 | 45 / 47 | 14 / 15 |
| Fitted points | 4,771 | 10,214 | 3,023 |
| Period d | 0.94145023 [0.94144454, 0.94145688] | 0.94145242 [0.94145055, 0.94145425] | 1.33822200 [1.33819739, 1.33824425] |
| Epoch BJD TDB | 2459100.088226 | 2459115.151468 | 2459073.814767 |
| Period offset s | −0.173 | +0.017 | −0.853 |
| Midpoint offset min | +4.81 | +4.82 | −2.41 |
| Duration h | 2.2018 [2.1961, 2.2072] | 2.1963 [2.1918, 2.2005] | 2.1923 [2.1781, 2.2079] |
| Midpoint depth % | 1.0957 [1.0936, 1.0978] | 1.0944 [1.0925, 1.0964] | 2.7174 [2.6965, 2.7332] |
| Radius ratio | 0.09892 [0.09878, 0.09906] | 0.09860 [0.09845, 0.09874] | 0.15587 [0.15538, 0.15629] |
| Scaled semimajor axis | 3.404 [3.378, 3.432] | 3.453 [3.429, 3.476] | 5.096 [5.025, 5.170] |
| Impact parameter | 0.413 [0.395, 0.430] | 0.377 [0.361, 0.394] | 0.410 [0.385, 0.431] |
| Residual RMS ppm | 590 | 582 | 3,144 |
| Fit and resampling s | 8.42 | 16.83 | 5.84 |

All three fits accepted 256 resamples each and none had fitted b² below
10⁻⁵. The intervals condition on the event selection and baseline.
The radius-ratio intervals for the overlapping WASP-18 analyses have
a small gap. Stellar activity, dilution, local normalization, red noise,
limb darkening and changes in temporal coverage are potential contributors.
Comparisons with the earlier visits must also account for these effects
and the [original sensitivity checks](fits.md#sensitivity-and-verification).
These offsets alone cannot establish a change in the orbits or radii.

## Offline replay and verification

Use the locked checkout. Point `SNAPSHOT` at a closed, independently
restored store containing the exact later-visit checkpoints. The model
writes only to `results/returns_fit/`. A repeat verifies the source pins,
embedded report checksum and provenance before reuse.

```sh
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
.venv/bin/python -m experiments.returns_fit --root "$SNAPSHOT"
EXOSEEKER_RETURN_FIT_STORE="$SNAPSHOT" .venv/bin/python -m pytest -q tests/test_fit.py tests/test_returns_fit.py
```

To attach to a separate, writable clone with the exact same source
products, runs and BLS checkpoints, use

```sh
.venv/bin/python -m exoseeker.cli --root "$CLONE" attach-fit results/returns_fit/*.json
```

The three original files contain all bootstrap draws, binned model and
residual series, timestamps and input digests. Timestamps and runtime
change on recomputation.

| File | Original SHA-256 |
| --- | --- |
| 100100827-s29.json | `1dbd18f2fe00bd7aec391b641e553a7fe8f04db0cc22eb2996618d1845cb1c25` |
| 100100827-s29-s30.json | `45a47c584075a4a1449d1b22ca580ac27f82cd734ec85208fd68de6dbf5637b6` |
| 402026209-s28.json | `e41406093f5c18833abdd4179e165246501256050fcec609ac2a3bd6b614272a` |

The three reports passed the cache replay. Eight tests passed in 7.73 s.
A fresh WASP-4 fit reproduced its signal, plot and all bootstrap draws
exactly on this host. The CLI attached all three reports twice to a
private clone with a single link for each. A deliberately wrong BLS
comparison digest with a recomputed outer checksum was rejected.
The experiment and tests left the source snapshot and live store untouched.
