# Two missed binary controls, post hoc • 2026-12-19 UTC

These are selected errors in the [original pilot](benchmark_pilot.md). Both
Sector 2 SPOC light curves and the [MAST TESS-EBs v1.0
catalog](https://doi.org/10.17909/t9-9gm4-fx30) were already pinned on
2026-12-19 UTC. We used signal 1 in both catalog rows. No new observations
or external queries. These hosts have now informed development. Preserve
the original held-out results, flags and thresholds. Use independent hosts
for future tests.

## What changed in the diagnostic

Both original measurements reproduced exactly. We then extended the
coarse BLS duration grid by 6 through 10 h at 1 h intervals and the fine
grid through 10 h at 0.1 h intervals. We kept the 0.5–8 d search band,
photometry, detrending, period refinement and scoring fixed. Endpoint
residuals compare first and last sampled box centers to the nearest
catalog primary or half-cycle. The EB rule requires period agreement
within 0.2% and both offsets within one fitted duration.

| TIC | Grid cap h | Peak d | Period error | Endpoint offsets min | Width h | Depth % | Half-phase depth % |
|---|---:|---:|---:|---:|---:|---:|---:|
| 9727392 | 5 and 10 | 4.53425412 | −0.0069% | +1.79, −0.47 | 4.2 | 2.066 | 0.109 |
| 25078924 | 5 | 0.90000207 | −0.4844% | +47.33, −141.92 | 5 | 4.328 | 0.240 |
| 25078924 | 10 | 0.90594568 | +0.1728% | −246.98, −181.71 | 10 | 3.312 | −2.466 |

Fixed-period probes independently optimized epoch and width below half
a cycle. Entries are Astropy BLS likelihood-objective values divided by
the corresponding refined search peak, descriptive only. Asterisks mark
periods outside the search band. The 0.45219 d probe allowed up to 5.4 h
on the extended grid.

| TIC | Grid cap h | P/2 | Catalog P | 2P |
|---|---:|---:|---:|---:|
| 9727392 | 5 and 10 | 0.567 | 0.999 | 0.485* |
| 25078924 | 5 | 0.671* | 0.816 | 0.357 |
| 25078924 | 10 | 0.602* | 0.997 | 0.310 |

## Interpretation

**TIC 9727392** matched P = 4.53456793 d. Six events, a primary below
5% and odd/even depths of 2.058% and 2.074% left the half-phase test
as the remaining possible flag. Its decrement exceeded five formal
errors (one error 0.00849 percentage points), yet reached only 5.29%
of primary depth against the 20% requirement. Correlated noise and
baseline changes limit the formal errors. Neither catalog secondary
fit is populated in this snapshot. A shallow apparent decrement alone
cannot establish a secondary eclipse.

**TIC 25078924** failed the period test alone at P = 0.90438268 d.
The wider fit brings the period inside tolerance while worsening
absolute timing. Its 10 h box permits offsets up to 600 min. Both
widths hit the ceiling.
The wider box spans 46% of a cycle and its opposite window is brighter.
The fit is sensitive to broad, changing modulation. Neither the wider
period nor the near-half-period probe establishes a corrected recovery.

To inspect variability we folded at each catalog ephemeris in 100
equal bins centered at phase zero and multiples of 0.01. We took
three-bin medians around each quarter cycle and referenced deficits
to the mean of the two quadratures. The 95th minus 5th percentile
of bin medians relative to that mean went from 0.28% to 0.21%
for TIC 9727392 and 9.46% to 8.44% for TIC 25078924 after detrending
PDCSAP. For TIC 25078924 the minimum stayed at bin zero in both
elapsed-time halves. The maximum fell at 0.31 then 0.32. The half-phase
deficit shifted from 4.38% to 0.63%. Asymmetric quadratures compromise
that reference. A constant single box can absorb this changing baseline
and misplace the eclipse. Physical variability, contamination and
instrumental effects remain unresolved. A separate prospective study
could compare local eclipse timing with a varying baseline on new hosts.

## Offline reproduction

Run in the original locked environment with the existing pilot cache.

```sh
export PYTHONPATH=src OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
.venv/bin/python -m experiments.pilot_diagnostics.run
EXOSEEKER_PILOT=results/pilot .venv/bin/python -m pytest -q tests/test_pilot_diagnostics.py
```

The analysis verifies original checksums, reads only the two pinned
FITS files and associated metadata, and writes a separate immutable
JSON in `results/pilot_diagnostics/`. This run produced SHA-256
`e813a5af9baf36aa2abedf89dd765ffdc41c3bcf40e2014cc848b404b4974394`
in 4.67 s wall time. Three tests passed in 4.81 s including both real
controls. There is no estimate of revised classification performance.
