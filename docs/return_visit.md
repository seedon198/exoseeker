# Returning TESS control stars · protocol fixed 2026-12-19 UTC

Use four two-minute SPOC light curves from three previously inspected
development hosts. This is a bounded test of acquisition, independent
scheduling, sector reuse and later-visit ephemeris recovery. The stars
are known controls. Their selection precludes any population estimate.
No other products, new stars, pixel data or candidate search are in scope.

The existing public [MAST CAOM](https://mast.stsci.edu/) records on
2026-12-19 UTC listed the following obsids, selected before retrieving
photometry. Cap each transfer at 4,000,000 bytes. Verify FITS identity,
full-HDU checksums, units, time system and cadence before pinning SHA-256.
Require the public archive name, obsid, release and TIC to agree with
the frozen list. Retain mismatches for investigation.

| Host | Sectors | Obsids | Tests |
| --- | --- | --- | --- |
| WASP-18, TIC 100100827 | 29, 30 | 27903016, 27975070 | First 29, then combined 29 + 30 |
| WASP-4, TIC 402026209 | 28 | 27822320 | Sector 28 only |
| TIC 9054370, catalogued EB | 29 | 27898903 | Sector 29 only |

Apply the unchanged [control method](scientific_methods.md) and
[references](../src/exoseeker/controls.json) across all four searches.
The known-planet checks use 0.2% period, 20 min epoch, 35% depth and
duration tolerances with at least three sampled events. Record the binary
alias and flags separately. A linear ephemeris may drift. A failed
comparison must remain visible. Keep the original earlier-sector
reports. Combining old and new visits across years is outside this
short-baseline grid. Compare the stored graph to require one download
and one preprocessing result per new product. Reconciliation of an
unchanged inventory must enqueue zero new jobs.
