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

## Measured results · 2026-12-19 UTC

The installed worker used [validation plan v1](../config/return_campaign.json)
with frozen ID `b4bd26561b6c1b86b9e2aab1415c01f8951e76b15631e1bc404ab92d2eb87380`.
The [four verified FITS files](../src/exoseeker/returns.json) were seeded
from the bounded acquisition. The worker checked published CAOM inventories
for each host at admission. There were 10 eligible public products for
WASP-18, eight for WASP-4 and four for TIC 9054370. Only the four exact
pinned inputs entered this plan.

| Host | Sector | BLS period (days) | First BJD TDB epoch | Depth (%) | Width (h) | Sampled events | Result |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| WASP-18 b | 29 | 0.94142427 | 2459088.79113 | 1.0102 | 1.9 | 21 | Known control recovered |
| WASP-18 b | 29 + 30 | 0.94145156 | 2459088.79113 | 1.0049 | 1.9 | 47 | Known control recovered |
| WASP-4 b | 28 | 1.33813686 | 2459063.10937 | 2.3844 | 1.8 | 15 | Known control recovered |
| TIC 9054370 | 29 | 1.59502839 | 2459089.23000 | 2.9580 | 1.8 | 12 | Binary half-period alias, odd/even mismatch |

Digits identify grid outputs. They do not estimate precision. Review
[the four TLS results](return_tls.md) and [conditional event-bootstrap
fits](returns_fit.md) for model dependence. The TESS-EBs and planet
labels for WASP-18 still conflict. The half-period alias survived both
algorithms. All results use preselected controls. A matching label was
available for the exclusion. This measures no blind rejection rate.

The first scratch run quarantined three downloads because the pin
lookup compared a string TIC to an integer. Normalizing the identifier
and retrying only those jobs recovered the graph. The live worker
completed 36 additional job identities in about 13 s of summed stage
time, excluding inventory, offline TLS and physical models. The two
WASP-18 runs share exactly three checkpoints for Sector 29, covering
download, validation and preprocessing. Re-registering and draining
a private copy did not add an attempt. The four archived reports are
linked in [Campaigns](http://127.0.0.1:8766/#campaigns).
