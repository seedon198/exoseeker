# ExoSeeker methods in diagrams

The first diagram follows a real TESS control through the worker. The second
shows a separate experiment with synthetic signals. Neither produces a
discovery claim.

## How can a binary look like a planet?

![A two-minute TESS light curve passes file and quality checks, normalization, a periodic search and evidence review. The strongest period for the binary TIC 9054370 is half its orbital period.](diagrams/transit-pipeline.svg)

In Sector 2 the strongest **Box Least Squares (BLS)** peak for TIC 9054370
was 1.59494 days. The catalogued binary period is 3.18996 days. Folding
at the shorter period overlays alternating eclipses. Their unequal depths
help explain why this case merits a closer look. Transit Least Squares
also returned the short period. Both methods used the same observations.

The [control protocol](scientific_methods.md#measurement) selects
quality-zero SPOC PDCSAP samples, splits gaps over 0.2 days and divides
flux and errors by a local median. The weighted search refines the
strongest peak independently of the reference period. See the
[measured values](implementation_status.md#measured-results--2026-12-19-utc),
[second search](tls.md) and [catalog comparisons](catalogs.md).
The [pixel analysis](pixels.md) leaves nearby sources unresolved.

## Can we recover an added transit signal?

![On two development stars, masking recovered 196 of 640 injected signals and template subtraction recovered 262. Subtraction also triggered more often in both sets of transformed controls.](diagrams/injection-recovery.svg)

The [paired experiment](calibration.md) reused WASP-18 and WASP-4.
Each injection trial applied the same BATMAN transit model to both
copies of a light curve before local detrending. Method A removed known eclipse windows.
Method B kept those samples and subtracted a phase template after filtering.
The [scoring rules](paired_trials.md#fixed-design) checked period, timing
and coverage, counting half-period and double-period aliases as misses.

For each star and method the experiment fixed a threshold using 999
random patterns of sign changes in time blocks. It then tested 1,000 fresh
patterns per star without injecting planets. These controls measure
triggers on transformed data. They cannot estimate a survey false-positive
rate.

| Paired test | Mask windows | Subtract template |
| --- | ---: | ---: |
| Injected signals recovered | 196 / 640 | 262 / 640 |
| Recovery with adequate coverage in both methods | 196 / 542 | 226 / 542 |
| WASP-18 sign controls triggered | 42 / 1,000 | 69 / 1,000 |
| WASP-4 sign controls triggered | 43 / 1,000 | 59 / 1,000 |

**More recoveries came with more control triggers.** The
[completed trial](calibration.md#completed-run--2026-12-19-204601-utc)
and [paired audit](calibration.md#post-hoc-audit-of-paired-sign-triggers--2026-12-20-utc)
leave a sensitivity gain at matched trigger rates unproven. A population
test would need independent stars and a new protocol.
