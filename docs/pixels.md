# TIC 9054370, Sector 2 aperture and eclipsed light

This optional follow-up addresses the nearest [Gaia neighbour](gaia.md)
of one eclipsing-binary control. It makes no candidate or source
identification decision. Measurements and source access on 2026-12-19 UTC.

## Verified light-curve product and aperture

Use the [MAST SPOC light curve](https://mast.stsci.edu/api/v0.1/Download/file/?uri=mast:TESS/product/tess2018234235059-s0002-0000000009054370-0121-s_lc.fits)
pinned in [controls.json](../src/exoseeker/controls.json). Read the
APERTURE extension WCS in ICRS and extract the bit of value 2 for the
optimal aperture. The mask has 22 pixels, in agreement with NPIXSAP.
See the [NASA product definitions](https://heasarc.gsfc.nasa.gov/docs/tess/data-products.html)
and the [TESS data products description, Rev F, September 2020](https://ntrs.nasa.gov/api/citations/20205008729/downloads/EXP-TESS-ARC-ICD-TM-0014-Rev-F_v2.pdf).
Pixel coordinates below use the stamp's lower left pixel centre as (0, 0).
For the eight DR3 positions in the 90 arcsec field, project to the WCS
and test the nearest pixel centre against the mask.

* The provisional target projects to (5.632, 6.371). Its closest neighbour,
  Gaia DR3 2435808861325313920, projects to (6.254, 6.828). Their displacement
  is (+0.6225, +0.4578) pixels, norm 0.7727. **Four** additional Gaia sources
  project inside the nominal aperture. Those projections alone cannot
  determine how much flux entered the aperture.
* The FITS light-curve header gives CROWDSAP 0.99668115 and FLFRCSAP
  0.94114125. The former gives a modeled combined contaminating fraction
  of 0.331885% of aperture flux. The latter is the fraction of target light
  entering the aperture. Neither is a direct measurement of the particular
  neighbour's flux. Under a fixed, correct crowding model and an unaffected
  target, even complete extinction of all contaminating light would be too
  small to account for either observed eclipse. A missing or misidentified
  blend, instrument response, systematics or a wrong model can invalidate
  this bound. No Gaia G to TESS magnitude conversion was made.

### First moments

Use the published [TESS-EBs v1.0](https://archive.stsci.edu/hlsp/tess-ebs)
signal 1 ephemeris, P = 3.1899594642233366 d and midpoint 1357.1353045784
BTJD under the [control time convention](scientific_methods.md). Evaluate
phase zero and phase one-half separately. Keep QUALITY zero and finite
TIME, SAP_FLUX, MOM_CENTR1/2 and POS_CORR1/2. For each predicted midpoint,
average within ±0.5 h and over each 2–3.5 h flank. Require at least 15
cadences per group. Interpolate linearly between the flanking means to
the average time of the central samples. The following results use
observed flux and centroid series in the original SPOC light-curve FITS.

For each cadence form the vector (F, Fx, Fy) with aperture flux F and
measured centroid (x, y). Compute the out-of-eclipse vector O and the
deficit vector D = O − in-eclipse mean. The position of the lost light
relative to the out-of-eclipse photocentre is

```
( Dx / DF − Ox / OF,  Dy / DF − Oy / OF )
```

Repeat after subtracting the POS_CORR series from the centroids before
forming the moments. This tests sensitivity to pointing. Use simple
component medians and unscaled median absolute deviations across events.

| Phase | Events | Median SAP deficit | Raw offset (x,y) px | Pointing-adjusted offset (x,y) px | Adjusted MAD (x,y) px |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 8 | 3.7010% | (−0.0018, −0.0022) | (−0.0041, −0.0020) | (0.0019, 0.0021) |
| 0.5 | 8 | 3.3057% | (−0.0013, −0.0041) | (−0.0063, −0.0050) | (0.0021, 0.0026) |

The lost-light displacement is small compared with the geometric offset
to the resolved neighbour. This comparison is relative to the blended
photocentre. The first moments assume compatible flux and centroid
weighting. They can be biased by aperture truncation and pointing. The
MAD is descriptive scatter only. A calibrated pixel response function
(PRF) fit, centroid covariance and independent localization remain open.

## Direct pixel result

The complete 57,038,400-byte TPF passed verification. For each accepted event
use exactly the same three windows to form a 13-row by 11-column difference
image from calibrated FLUX. Require finite aperture values and zero QUALITY.
At each aperture pixel subtract the central mean from the linearly
interpolated out-of-event mean. Take a pixel-wise median of the **eight
event images per phase**. Each phase peaks at column 6, row 6, the pixel
containing the provisional host's nominal WCS centre. The closest Gaia
neighbour's centre rounds to column 6, row 7.

| Phase | Peak deficit (electrons/s) | Deficit at (6,7) (electrons/s) | Median direct moment offset (x,y) px |
| --- | ---: | ---: | ---: |
| 0 | 1050.86 | 733.91 | (−0.00176, −0.00223) |
| 0.5 | 951.36 | 629.82 | (−0.00125, −0.00411) |

Across the sixteen raw flux-difference images, the largest component-wise
difference from the uncorrected light-curve first-moment offsets is
6.05 × 10⁻⁸ pixel or less. This tests the extraction arithmetic with shared
measurements. The median peak and small relative offsets are consistent with
eclipses near the bright photocentre. A peak pixel is insufficient to isolate
the true source at sub-pixel separation. No pointing registration, PRF fitting,
statistical exclusion of the neighbour or validation of a new planet follows.

The first direct transfer reached its 240 s budget. A single sequential
range request completed the file without discarding the first segment.
The first checksum pass initially refused an empty TARGET COSMIC RAY
extension with no CHECKSUM keyword. The validator now permits this specific
zero-byte payload. The primary, PIXELS and APERTURE HDUs all satisfy the
padded checksum convention. The entire file matched the archive ETag,
including the auxiliary header. Local SHA-256 pin
`37314d515617b3e436d72178d04f6e5ef883b80951aaeedf77572adb569f4b0e`.
The experiment now has five passing tests including a complete real-image
integration test, which skips when the optional files are unavailable.

## Reproduction and target pixel file

Run the first command with the verified LC and Gaia JSON already on disk.
It uses a full target pixel file only if one has passed integrity checks
in the cache. The second command explicitly requests or resumes the single
chosen product and then runs the diagnostic.

```sh
PYTHONPATH=src .venv/bin/python experiments/pixel_check.py
PYTHONPATH=src .venv/bin/python experiments/pixel_check.py --download
.venv/bin/python -m pytest -q tests/test_pixels.py
.venv/bin/exoseeker attach-pixels results/pixels/*.json
```

The initial sector-wide script request timed out. Instead the
[MAST CAOM Products](https://mast.stsci.edu/api/v0/_services.html) query
for obsid 60881717 verified this [public target pixel file](https://mast.stsci.edu/api/v0.1/Download/file/?uri=mast:TESS/product/tess2018234235059-s0002-0000000009054370-0121-s_tp.fits)
from spoc-5.0.11-20200915. Its archive size is 57,038,400 bytes. The downloader
uses the STScI public S3 endpoint returned by MAST, checks the exact byte
range and size, and compares the ETag of this specific object to its
MD5 digest as a transfer check. The digest does not authenticate the file.
The SHA-256 pin, available padded FITS checksums, host, sector, release, cadences, times
and aperture must agree before pixel differences are used. Run only one
downloader. A transfer interrupted before completion leaves a .part in
data/pixels for resumption. Never interpret partial data.

Each run saves a new content-addressed JSON under results/pixels. It
records the projected aperture, Gaia positions, event measurements, input
checksums, code digest and access time. A null tpf_sha256 means LC moments
only. With a complete TPF, each event also stores the out-minus-in image
in electrons per second, zero outside the mask, and its direct aperture
moment displacement. Whole-image sub-pixel registration is not performed.
Before attachment keep independent copies of these files. The optional
command `.venv/bin/exoseeker attach-pixels results/pixels/*.json` links the
diagnostics to the matching LC and previously attached [Gaia field](gaia.md).
A complete TPF must be present for attachment of pixel-derived results.
Use only a trusted local output. A hash alone cannot establish authorship.
Four offline tests passed for moment arithmetic, event coverage and linear
drift, rejection of incorrect HTTP ranges, and WCS-to-mask geometry.
