# Observatory fonts

The dashboard uses [local font faces](../src/exoseeker/static/fonts/fonts.css)
with relative URLs and swap rendering. Both families use the Latin subset
in normal style. Keep system fallback fonts for unsupported characters,
including scientific symbols. Serving these files needs no external
requests, API keys or font account.

## Sources and licenses

Retrieved on 2026-12-20 UTC from the public npm registry. Each archive
matched its published npm `dist.integrity` SHA-512 before extraction.
The package name and version were checked against the embedded
`package.json`. Only the selected regular files under `package/files/`
and the corresponding `package/LICENSE` were copied. The font files and
license texts remain byte-identical to the package members. No package
installation or lifecycle script was used.

| Family | Registry package | Upstream font metadata | License and copyright |
|---|---|---|---|
| [Archivo](https://fontsource.org/fonts/archivo) | [@fontsource-variable/archivo 5.3.1](https://registry.npmjs.org/@fontsource-variable/archivo/-/archivo-5.3.1.tgz) | v25, modified 2025-09-08, embedded version 2.001 | [SIL OFL 1.1, Archivo Project Authors](../src/exoseeker/static/fonts/archivo-OFL.txt) |
| [IBM Plex Mono](https://fontsource.org/fonts/ibm-plex-mono) | [@fontsource/ibm-plex-mono 5.3.2](https://registry.npmjs.org/@fontsource/ibm-plex-mono/-/ibm-plex-mono-5.3.2.tgz) | v23, modified 2026-11-11, embedded version 2.3 | [SIL OFL 1.1, IBM Corp.](../src/exoseeker/static/fonts/ibm-plex-mono-OFL.txt) |

### SHA-256 inventory

| File | Bytes | SHA-256 |
|---|---:|---|
| archivo-5.3.1.tgz | 1,068,060 | `614c0f1e7b52bf6389f96cdc372905858403baa99f9a485cd49812d56cae568c` |
| ibm-plex-mono-5.3.2.tgz | 1,473,166 | `e73bc289e7aa6fce40fd3b2fae6fe7e2d8c1d3398993eecbf2c7f4d7f45ce4a2` |
| archivo-latin-standard-normal.woff2 | 90,104 | `e3a28eade21a900c7155a247757f4b2834c07bb7ef07ad7efa55cebaac1e8f5e` |
| archivo-OFL.txt | 4,503 | `c3c8402eec0e31dc9a76851235b1c02a0bb821488b2db8e35bcc2ab60ca8fc2b` |
| ibm-plex-mono-latin-400-normal.woff2 | 14,648 | `7ced53420784c93cecccb7c27237594f0e41e5a7990581565f0aef8eda9e9d2f` |
| ibm-plex-mono-latin-500-normal.woff2 | 14,904 | `6e618344335cc436ffd25deba4f4cb5a60ca6c3a4832e67f236ca43922f74eea` |
| ibm-plex-mono-OFL.txt | 5,299 | `23b0a9d0c6d3f140a0b77e483c5cfa6bba574325ef5cb189ed9f2fec4884533f` |

The two tarballs are provenance references only. To check the five
vendored package members locally, run from the repository root.

```sh
shasum -a 256 src/exoseeker/static/fonts/*.woff2 src/exoseeker/static/fonts/*-OFL.txt
```

## Verification

Inspection of the Archivo `fvar` table found both `wdth` (62–125,
default 100) and `wght` (100–900, default 600) in the package's
`standard` file. An initial check assuming the package metadata's
weight default of 400 failed. Use explicit CSS weights. IBM Plex
Mono's two static files report weights 400 and 500 in the OS/2 table.
The CSS uses each package's Latin ranges from `unicode.json`.

In an isolated Chrome 159.0.8154.110 check, all three faces loaded.
At 44 px and weight 400, the text `ExoSeeker 0123456789` measured
315.86, 470.39 and 601.56 CSS pixels at Archivo stretches of 62%,
100% and 125%. Weight 900 at 100% measured 556.61 pixels. Both
IBM Plex Mono weights measured 528 pixels. Request interception served
only the local stylesheet and three fonts to the test page. This check
covered the faces independently of the deployed dashboard.
