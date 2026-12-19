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
