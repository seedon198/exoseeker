# Primary event shape warning · protocol v1 · 2026-12-20 UTC

Does a repeated decrease in flux towards the middle of a primary event
add a review warning for at least one more matched eclipsing binary (EB)
without newly warning on a matched planet? The [previous secondary
test](../../docs/prospective.md) failed its own criterion. Keep that
outcome. Test a **single** new shape warning independently of it, against
the original [worker flags](../../src/exoseeker/science.py). Never reject
a candidate or modify the worker based on this experiment.

## Frozen experiment

Use only the separately frozen new TESS host manifest and its v2 partition,
one identified two-minute public SPOC product per host. Split by host
before opening photometry. Commit the protocol, code and sample before
measuring. Pin calibration inputs before analysis. Save all measurements
in a partition before scoring against catalog ephemerides. Commit the
cutoff from calibration before obtaining evaluation photometry. Pin all
evaluation bytes before measuring. No replacements or outcome-dependent
omissions. If any file or pass fails, the result remains incomplete.
Reacquisition or checkpoint reuse must preserve exact verified inputs.
Count calibration separately. Keep all exposed hosts out of future
independent testing. Git chronology is a local record only.

Run the [original preprocessing, search and flags](../../docs/scientific_methods.md)
unchanged on each file. Use only photometry and the single measured BLS
box in the shape calculation. No reference duration, planet type, SNR cut,
alternative detrending, phase optimization or repeat searches.

## Proposed score

Use the predicted sampled primary centers. In units of the measured
box width, x is the signed time offset. Exclude cases with nonpositive
fitted depth or a period of three widths or less. Compute a central
median C for |x| ≤ 0.15, separate left and right wing medians W for
0.30 ≤ |x| ≤ 0.48, and two outer shoulder medians S for
0.85 ≤ |x| ≤ 1.25. Each of the five regions needs at least four
cadences. Store every supported event with the point counts.

* D = mean(S) − C is the event depth relative to local shoulders.
  A = mean(W) − C measures how far the wings rise above the center.
  For a noiseless flat box A = 0. For an ideal centered triangular
  decrement that vanishes at |x| = 0.75 with uniform sampling, A/D
  approaches (0.39 − 0.075)/(0.75 − 0.075) ≈ 0.47. The adopted floor
  of 0.35 is an engineering choice between these examples. Grazing
  planets, limb darkening, timing errors, cadence, gaps, blends and
  preprocessing can all affect the contrast. Shape cannot identify a source.
* Require four supported events. A host with insufficient support has a
  null score. For each event compute a working error for A using the
  [previous median approximation](../../docs/prospective.md). Sum
  π/2 × sum(error²)/count² for the core and one quarter of this
  expression for each wing, then take the square root. Use the larger
  of the median event error and 1.4826 times MAD(A) across events,
  multiplied by √(π/(2N)), as a scale for the median over N events.
  This heuristic omits correlation and peak selection.
* Require D > 0 and **both** wings above C in at least 80% of supported
  events, plus median(A) greater than four times its scale. Score
  median(A)/median(D) if both requirements hold, zero otherwise.

## Scoring and decision

Reuse [fixed endpoint matching](../prospective/methods.py). Require
at least three sampled events, relative period error ≤0.002, and both
the first and last measured centers within 20 min of a predicted
planet event at the fundamental. For EBs allow period ratios 0.5, 1
and 2 with 60 min tolerance at phase zero or half. Preserve unmatched
signals as unresolved even if they carry warnings.

Set the cutoff to the maximum of 0.35 and all supported scores of
matched, initially unflagged calibration planets. Only scores strictly
above this threshold add the warning. The rule cannot remove warnings.
No EB scores set the cutoff. Give descriptive two-sided
[Wilson 95% intervals](https://doi.org/10.1080/01621459.1927.10502953)
for proportions under an independent binomial model using the
[pilot implementation](../pilot/run.py). Count matched EBs warned,
matched planets unflagged, newly warned matches and unsupported or
unmatched cases, each divided by **all** hosts of that class in its
partition. Report individual outcomes.

The evaluation criterion requires at least two eligible calibration
planets, at least half of the evaluation planet set matched with
supported scores and no initial warnings, at least one newly warned EB
match and zero newly warned planet matches. Retain all results even
if eligibility or the criterion fails. Do not revise the threshold.
Small selected samples, conditional matching, shared observations and
uncertain reference labels preclude population-level conclusions, a
calibrated false-alarm rate or a claim of superiority. No injections
or discovery candidates enter this test.
