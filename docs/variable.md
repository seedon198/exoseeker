# Rotational variability control

## Design frozen before photometry · 2026-12-19 UTC

Select one development star, TIC 50745582. [Howard et al. 2020,
Table 1](https://diposit.ub.edu/dspace/bitstream/2445/207422/1/230268.pdf#page=4)
identify this M2 flare star by TIC and coordinates and give an Evryscope
rotation period of 4.3742 ± 0.0006 d. They also report rotation in
Sector 6 TESS data. [Published June 4, 2020](https://doi.org/10.3847/1538-4357/ab9081),
accessed 2026-12-19 UTC. We chose a published variable with a period
inside the pilot search range and known TESS modulation. Its variability
label is independent of ExoSeeker. Its photometry is already studied.

One targeted [MAST CAOM](https://mast.stsci.edu/api/v0/invoke) inventory
query by TIC with collection TESS and provenance SPOC returned four
records. The only Sector 6 row was public, 120 s, observation 62247665.
The [design](../config/variable.json) fixes the inventory digest, one
product and a 5 arcsec coordinate sanity check. The TIC differs from all
current development, held-out pilot, calibration, multi and single-event
hosts. Stop on missing data or identity mismatch. No substitutions.
Use one thread and one FITS file of at most 4,000,000 bytes.

Run the unchanged [pilot](benchmark_pilot.md) strongest BLS peak once
without feeding in the rotation period. Preserve every flag and report
the nearest relative offset to half, equal or double the rotation period
(double lies beyond 8 d). Apply the pilot's 0.2% period tolerance for
description only. No epoch test for evolving spots. Describe the
peak-to-peak amplitude of an unweighted constant plus sine and cosine
least-squares fit at the fixed published rotation period before and
after the pilot detrend. These values describe retained variability.
They carry no detection significance. A period match would raise a
rotation concern. A mismatch leaves the cause unresolved. Neither
result establishes a planet-free star or a false-positive rate. Keep
all results outside the operational store.

## Result · 2026-12-19 UTC

Design commit `9e3439b` preceded FITS acquisition. One [SPOC light
curve](https://stpubdata.s3.us-east-1.amazonaws.com/tess/public/tid/s0006/0000/0000/5074/5582/tess2018349182500-s0006-0000000050745582-0126-s_lc.fits)
of 1,598,400 bytes passed identity, HDU, checksum, cadence and time
checks. DATA_REL 42, PROCVER spoc-5.0.20-20201120. Header position
83.018761°, −3.091448° differs by 0.553 arcsec from Table 1 without
proper-motion adjustment. File SHA-256
`3712346f8c5b3a6fbbd20a675be8f344529de1429bdc81c58d86b359d11d87aa`.

**Unflagged peak of unresolved origin.** The 14,644 retained cadences
span 21.772 d. The strongest box recurred at 1.11846628 d with 19
sampled windows, 2.545% depth and a width at the 5 h grid ceiling.
Its period was 48.86% below even the nearest prespecified comparator,
half the rotation period. Odd and even depths were 2.506% and 2.587%.
The opposite window was brighter (−1.856% signed depth). The
white-noise statistic of 845 assumes independent errors and omits the
search trials. It gives no calibrated astrophysical confidence here.

At the fixed 4.3742 d period the fitted peak-to-peak amplitude divided
by the fitted constant fell from 3.568% in PDCSAP to 0.0785% after the
0.75 d median detrend. This measures only one sinusoidal component.
Evolving modulation, other periodicities and instrumental or processing
effects remain possible. CROWDSAP 0.53065 in the LIGHTCURVE header
estimates the target contributes only about 53% of the flux in the
optimal aperture. This does not measure residual contamination in
PDCSAP. Source attribution would require independent localization.
No candidate, false-positive label or threshold change follows.

## Replay

Use the locked environment from the repository root. The first command
defaults to offline analysis. Append `--fetch` on a fresh machine to
retrieve the one byte-pinned product. The original CAOM snapshot is
retained separately at `results/variable/caom-50745582.json` with the
digest in the design. Replay uses the frozen product identity.

```sh
export PYTHONPATH=src OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1
.venv/bin/python -m experiments.variable.run
EXOSEEKER_VARIABLE=results/variable .venv/bin/python -m pytest -q tests/test_variable.py
```

Four tests passed in 0.98 s including the real FITS replay. Two offline
executions produced identical JSON in `results/variable/` with SHA-256
`40c2693055b2f6252e8538a896273b3a0e8d17b7a94118dc515a33451fb4e0f8`.
The environment and code digests are part of the output, so changes
to those inputs can change the report hash.
