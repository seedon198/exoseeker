# Repeated primary shape warning · 2026-12-20 UTC

This [frozen experiment](../experiments/blind/protocol.md) tests one
additional review warning for eclipsing binaries (EBs). A light curve with
a narrow, centrally concentrated dip can look different from a nearly
flat-bottomed event. The proposed score compares the middle of each
primary dip with both of its wings using the measured box width. Both
sides must show the effect across at least 80% of supported events. See
the [implementation](../experiments/blind/score.py) for the noise floor
and treatment of missing samples. The two arms share precisely the same
BLS detection and ephemeris match.

The [earlier secondary warning](prospective.md) failed its frozen rule.
It remains outside both arms. The [independent host set](blind_cohort.md)
uses 24 new TESS control targets with one light curve per host. Only
photometry and the BLS measurements enter the diagnostic. An independent
ephemeris comparison follows after all blind measurements in each
partition. The reference labels and assignments are visible in Git.
Blinding here concerns the inputs to the measurement code.

## Chronology

* The protocol at `ce4b5ed` preceded the split at `e50ac1f`, scoring
  code at `d40ea84` and acquisition constraints at `d352a29`. The eight
  calibration products were pinned at `df72f7f`. The [cutoff](../config/warning_cutoff.json)
  followed at `8f1f445`. Git records project order without an independent
  registration timestamp.
* Calibration found four eligible planets. The strict cutoff
  0.38976864695546776 was the maximum of their scores and the preset
  floor of 0.35. All four EB controls matched with zero warnings in
  either arm. EB scores did not set this cutoff. Keep this descriptive
  sample separate from evaluation.

* Calibration completed at 00:54:29 UTC. The sixteen evaluation
  products were pinned at `64a3c69` after committing the threshold.
  Evaluation completed at 00:55:42 UTC. All 24 verified products
  totaled 46,033,920 bytes. Summing the recorded measurement intervals
  gives 19.69 seconds on this Mac, excluding acquisition and verification.

## Held-out outcome

**The narrow review criterion was met by one binary.** Six of eight
planet signals and six of eight EB signals matched the reference
ephemerides. Only TOI-1644.01 (TIC 22843856) gained a warning. All
12 sampled windows there had supported local measurements with both
wings above the central median and positive depth. The median rise
0.002726 divided by median local depth 0.006345 gave a score of 0.42971.
Five matched binaries still passed without any warning. No warning
changed on a matched planet. Keep this diagnostic experimental.

| Endpoint | Original flags | With proposed flag |
| --- | --- | --- |
| Matched planets without a warning | 6/8 (40.9–92.9%) | 6/8 (40.9–92.9%) |
| Matched binaries with a warning | 0/8 (0–32.4%) | 1/8 (2.2–47.1%) |

The change within matched signals amounts to one new EB warning per
eight assigned EB controls (2.2–47.1%) and zero new planet warnings
per eight assigned planets (0–32.4%). Each class has 2/8 unresolved
ephemerides (7.1–59.1%) including 1/8 with unsupported shape (2.2–47.1%).
Intervals are descriptive 95% Wilson intervals under the protocol's
working independence assumption. The counts preserve all controls in
their original classes. Neither of the original warnings on unmatched
EB peaks counts as a success. An unmatched planet supplies no evidence
that the new warning is safe for its actual transit.

### Individual measurements

Columns show the TESS sector, measured period in days, number of
supported local events over sampled primary windows, and rounded
score. A zero indicates failed coherence, a dash indicates missing
support. The [frozen manifest](../config/blind.json) gives each
external epoch, period, label and source. The original report retains
full precision, aliases, endpoint offsets and all flags.

| Evaluation control | Sector | BLS period | Windows | Score | Outcome |
| --- | ---: | ---: | ---: | ---: | --- |
| HATS-28 b | 13 | 3.1805920 | 8/8 | 0 | Matched, no warning |
| NGTS-2 b | 38 | 4.5106185 | 4/4 | 0.11587 | Matched, no warning |
| OGLE-TR-10 b | 39 | 0.6248751 | 39/42 | 0 | Unresolved, no warning |
| WASP-25 b | 10 | 3.7650453 | 6/6 | 0.17977 | Matched, no warning |
| WASP-97 b | 2 | 2.0727779 | 12/12 | 0.18382 | Matched, no warning |
| WASP-168 b | 32 | 4.1537583 | 5/6 | 0 | Matched, no warning |
| MASCARA-4 b | 36 | 2.8241396 | 8/8 | 0.14626 | Matched, no warning |
| OGLE-TR-56 b | 39 | 7.0267687 | 2/3 | — | Unresolved, odd/even and depth flags |
| TOI-1644.01 | 18 | 1.8495962 | 12/12 | 0.42971 | Matched, added shape warning |
| TOI-368.01 | 29 | 1.3866640 | 15/15 | 0.12813 | Matched, no warning |
| TOI-1370.01 | 17 | 5.2649027 | 4/4 | 0 | Matched, no warning |
| TOI-1645.01 | 18 | 2.1722563 | 9/10 | 0.11871 | Matched, no warning |
| TOI-147.01 | 13 | 3.4229013 | 6/6 | 0 | Matched, no warning |
| TOI-1421.01 | 16 | 0.5173228 | 0/41 | — | Unresolved, odd/even flag |
| TOI-529.01 | 6 | 1.6660437 | 13/13 | 0.35344 | Matched, no warning |
| TOI-1555.01 | 15 | 2.1178443 | 10/12 | 0 | Unresolved, odd/even and half-phase flags |

| Calibration control | Sector | BLS period | Windows | Score |
| --- | ---: | ---: | ---: | ---: |
| WASP-99 b | 3 | 5.7519227 | 4/4 | 0.16872 |
| WASP-91 b | 1 | 2.7985998 | 9/10 | 0.17289 |
| HD 2685 b | 1 | 4.1268720 | 7/7 | 0.14315 |
| TOI-1937 A b | 34 | 0.9466851 | 24/24 | 0.38977 |
| TOI-432.01 | 5 | 2.2472120 | 10/10 | 0.19347 |
| TOI-353.01 | 29 | 1.2975728 | 16/16 | 0 |
| TOI-1637.01 | 18 | 4.0758699 | 5/5 | 0.14049 |
| TOI-1808.01 | 22 | 2.1072042 | 11/11 | 0 |

The maximum calibration score came from the planet TOI-1937 A b.
It exceeds the 0.35344 score for the matched TOI-529.01 binary.
A single threshold cannot separate even these selected scores.
These outcomes do not estimate population precision, establish an
advantage at equal false-alarm rates or validate physical sources.
Keep the live detection rules unchanged. Reserve all 24 hosts from
future independent tests. A follow-up needs distinct hosts, source
localization and a predeclared planet-warning budget.

## Offline verification

Use the same locked Python and the preserved original study directory.
The [read-only auditor](../experiments/blind/evaluate_audit.py) checks
source identities, the original report digests, catalog selection,
product hashes, FITS integrity, the calibration boundary and the paired
metrics recomputed from verified measurements. It never downloads or
rewrites a file. A clean replay has different wall times and file
digests. The regression compares measured signals, shapes, metrics and
decisions and checks restart and corruption handling on the temporary
copy. Preserve the complete original including metadata, products and
measurement records separately from the operational control database.

```sh
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
.venv/bin/python -m experiments.blind.evaluate_audit --folder results/blind
EXOSEEKER_BLIND=results/blind .venv/bin/python -m pytest -q -rs tests/test_blind_vetting.py
```

To reproduce only the scientific measurement from an intact frozen
FITS set, use an empty output directory. The evaluation command first
repeats calibration, verifies the original immutable cutoff and reuses
any valid checkpoints if interrupted. A damaged checkpoint requires
inspection and restoration. Never replace the original to force a pass.

```sh
replay=$(mktemp -d)
.venv/bin/python -m experiments.blind.evaluate evaluation --folder results/blind --output "$replay"
```

On 2026-12-20 UTC the original audit verified all 24 measurements.
The original evaluation report SHA-256 is
`ea3fc6cc84addb647f9bd99932c393c74f4800830be046cdbf75d44aaee111ee`.
The [regression](../tests/test_blind_vetting.py) passed 13 tests in
21.35 s, zero skipped. This includes an independent rerun on the same
input bytes, checkpoint reuse and detection of a corrupted scratch record.
