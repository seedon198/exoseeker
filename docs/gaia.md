# Gaia neighbourhood check for the TESS controls

On 2026-12-19 UTC four anonymous queries to the
[ESA Gaia Archive](https://gea.esac.esa.int/archive/) returned 66 DR3 rows
within 120 arcsec of the Sector 2 FITS positions. The narrower diagnostic
region contained **42 additional sources**. Only one of these lay within
21 arcsec of a provisional target position. Neither a nearby object nor a
sparse field determines which star hosts a dip.

| TIC | Provisional Gaia DR3 source ID | Offset from FITS (arcsec) | Additional sources within 90 arcsec | Without both PM components | Nearest (arcsec) |
| --- | --- | ---: | ---: | ---: | ---: |
| 100100827 | 4955371367334610048 | 0.609 | 18 | 4 | 26.725 |
| 402026209 | 6535499658122055552 | 1.646 | 11 | 1 | 30.885 |
| 9054370 | 2435808861325313792 | 0.928 | 7 | 1 | 14.449 |
| 8989778 | 2438737101308168576 | 0.097 | 6 | 0 | 41.216 |

TIC 9054370's nearest listed neighbour is Gaia DR3 2435808861325313920,
G = 15.053 versus G = 7.960 for the provisional host. TESS has a nominal
[21 arcsec pixel scale](https://heasarc.gsfc.nasa.gov/docs/tess/telescope_information.html).
That separation warrants inspecting the aperture, observing orientation and
difference images. Angular separation alone cannot identify pixel membership.
Gaia G magnitudes do not provide a TESS flux ratio. No dilution, eclipse
probability, astrophysical association or source localization is inferred.

## Reproduce

After obtaining the five [validation products](installation.md), run from the project root

```sh
PYTHONPATH=src .venv/bin/python scripts/gaia_neighbors.py
.venv/bin/python -m pytest -q tests/test_gaia.py
```

This optional script reads only the four checksum-pinned Sector 2 light
curves. It uses no database or credentials. The output is one
`results/gaia/<tic>.json` file per successful query. Repeated runs use a
UTC subdirectory if a destination exists. Publication is atomic and
refuses to replace existing files. Alternate local directories are available
with `--objects` and `--output`. A failed response produces no record for
that target, leaves older data intact and sets a nonzero batch exit code.
The JSON records the control input and hash, source ID strings, script and
lock digests, ADQL, endpoint, raw response SHA-256, retrieval time, retained
astrometry and geometry. Preserve the files with the code and lock.
The result represents Sector 2 only, even when associated with a combined run.

To attach the first batch to an existing development store, use
`.venv/bin/exoseeker attach-gaia results/gaia/*.json`. For a later batch
select the timestamped subdirectory printed by the script. This separate
command writes to SQLite. Attach only trusted local extracts. A matching
control product hash establishes which input the file claims to describe.
It cannot independently authenticate an archive response.

## Procedure and assumptions

1. Use the Sector 2 primary header RA_OBJ and DEC_OBJ as ICRS cone centre.
   Query Gaia DR3 at its reference epoch. A 120 arcsec search provides a
   margin around the 90 arcsec reporting radius, about four TESS pixels.
   These are development choices. Four anonymous HTTPS requests run serially,
   at least one second apart. Reject redirects, malformed records, more than
   500 sources per cone or over 1 MiB per response. No archive write access.
2. For each source with both Gaia proper-motion components, project from
   2016.0 to the sector's midpoint (approximately J2018.680) using the
   [Gaia DR3 source model](https://gea.esac.esa.int/archive/documentation/GDR3/Gaia_archive/chap_datamodel/sec_dm_main_source_catalogue/ssec_dm_gaia_source.html).
   An eastward component already includes cos(declination). Apply a spherical
   offset with position angle atan2(pmra, pmdec) east of north and distance
   elapsed Julian years times total proper motion in mas/year. This is a
   short-baseline approximation without parallax, perspective acceleration,
   orbital motion or uncertainty propagation. Preserve unpropagated sources
   explicitly. Extreme motion across the query boundary can be missed.
3. Use a unique projected source within 3 arcsec of the header position as
   a provisional target. The FITS position serves only as the search anchor,
   without assuming that the equinox is a coordinate epoch. If no unique
   source qualifies, retain an unresolved host and report neighbours relative
   to the FITS centre. This heuristic is not a release-specific TIC cross-ID.
   No claim of Gaia completeness, especially for close or faint blends.
4. Sort additional sources by separation. A proper follow-up requires a
   sector-specific aperture and point response, crowding and centroid analysis,
   comparison of in-transit versus out-of-transit images, and a search for
   unresolved companions. No source is automatically rejected.

The live check and four offline tests ran on 2026-12-19. Tests exercised
motion, null astrometry, large IDs, ambiguous counterparts, schema and
checksum failures, host restrictions and no-clobber publication. An initial
standalone pytest invocation could not import the scripts directory. The
tests now load the script by path and pass under both pytest entry points.
All documentation links were consulted 2026-12-19 UTC.
