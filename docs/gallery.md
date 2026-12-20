# ExoSeeker screenshot gallery

[Repository](../README.md) · [Dashboard controls](dashboard.md) · [Methods in diagrams](visual-methods.md) · [Validation results](implementation_status.md)

These images show real TESS control runs and explicitly labelled experiments.
They record the application at different times. Historical worker indicators
and campaign settings describe the captured session. No live service is
needed to read this guide.

[Signal explorer](#signal-explorer) · [Source checks](#source-checks) · [Validation studies](#validation-studies) · [Campaigns and dossiers](#campaigns-and-dossiers) · [Mobile](#mobile)

## Signal explorer

### From sectors to a folded transit

The WASP-18 b control combines Sectors 29 and 30. The vertical scatter is
observed flux. The chart places samples from different orbital cycles
around a common transit centre. See the [return-visit protocol](return_visit.md).

![WASP-18 b phase-folded photometry and sampled-event strip](screenshots/overview.png)

### Inspect the period search

Each point on the [Box Least Squares](scientific_methods.md#measurement)
periodogram represents a trial period. The display retains maxima in
blocks of the coarse grid. The strongest peak here is near 0.94145 days.
Additional peaks can be harmonics.

![BLS likelihood power with the selected period marked on the WASP-18 b search](screenshots/period.png)

### Inspect a single event

Selecting a tick isolates one predicted transit. The gap between ticks
shows elapsed time. This view shows the fourteenth sampled event for
WASP-4 b in Sector 28.

![WASP-4 b individual transit with its fitted box overlaid](screenshots/event.png)

### Compare a physical model with the data

An optional [BATMAN fit](returns_fit.md) uses its own normalization.
The white curve is the fitted transit profile. The residual view below
shows the remaining differences in parts per million. The intervals
depend on the assumed model and cannot establish planetary origin.

![Binned WASP-18 b measurements compared with the BATMAN model](screenshots/fit.png)

![Model residuals around zero, plotted in parts per million](screenshots/residual.png)

## Source checks

### Check associations and aliases

Two algorithms can return the same incorrect period on the same data.
For TIC 9054370 the half-period alias overlays primary and secondary
eclipses. [Review related detections](signal_review.md) without losing
the original measurements.

![Related control signals, uncertain timing and per-algorithm evidence for TIC 9054370](screenshots/signals.png)

### Locate the lost light

The [pixel test](pixels.md) compares eight primary and eight secondary
eclipses in Sector 2. Amber marks median flux loss inside the aperture.
Rings show projected Gaia positions. The green ring marks the provisional
host. The data leave nearby sources unresolved.

![Two difference images of TIC 9054370 with nearby Gaia sources marked](screenshots/pixels.png)

## Validation studies

### Test against known planets and eclipsing binaries

The [pilot](benchmark_pilot.md) matched all six planetary ephemerides.
Four of six binary controls matched and raised warnings. One matched
binary escaped the warnings and one remained unresolved.

![The twelve pilot controls with their reference and measured periods and warning outcomes](screenshots/pilot.png)

### Compare two ways of handling known transits

These cells count recoveries from [80 synthetic injections](paired_trials.md)
into real photometry. Each cell has ten draws. The subtraction method also
triggered more often on the controls.

![Masking and phase-template subtraction maps by orbital period and radius ratio](screenshots/paired.png)

The separate [conditional calibration](calibration.md) used 640
injections and transformed controls. The lower study records the
[failed secondary-warning test](prospective.md). Neither experiment
establishes a population false-positive rate.

![Completed calibration checkpoints and the rejected secondary-eclipse warning](screenshots/studies.png)

### Search for additional signals

The [TOI-270 study](multi.md) masks each detected signal before the
next pass. All three known signals were recovered in this selected
system. Each pass shares observations with the others.

![TOI-270 c, d and b in three successive searches of TESS Sectors 3 to 5](screenshots/multi.png)

### Handle a single event

The [TOI-2180 b study](single.md) recovered one event. The panel
separates periods that could be tested for another transit from those
with inadequate coverage. No unique period follows from the event.

![One transit in Sector 19 and the window-function test for repeat transits](screenshots/single.png)

## Campaigns and dossiers

### Track bounded processing

The [return-visit campaign](return_visit.md) checks four pinned visits
on three control hosts. Completed stages can reuse prior artifacts.
An active plan can coexist with a stopped worker.

![Return-visit campaign with four completed visits and a per-star breakdown](screenshots/campaigns.png)

### Review the evidence

The [Scientific Submission Centre](dashboard.md#scientific-submission-centre)
shows conflicting catalog labels alongside the recovered WASP-18 b signal.
The journal is private. [Draft packages](dossier.md) exclude its text.
The workspace cannot upload, publish or confirm a candidate.

![Evidence checks, private case journal and locked external milestones](screenshots/submissions.png)

## Mobile

The compact explorer retains the event selector and plot modes.

<img src="screenshots/mobile.png" width="390" alt="Narrow mobile view of the WASP-18 b control plot">

## Capture record

The overview, event, mobile and submission screenshots come from the
documented [local validation sessions](implementation_status.md). On
2026-12-20 UTC the additional captures used the `b446ca7` dashboard,
the verified 00:52:01 UTC snapshot and a read-only copy of its database.
Chrome loaded the local assets and in-process API responses with all
network requests intercepted. The worker and dashboard services remained
stopped. The restored snapshot accounts for the stale heartbeat display.
The first five-run validation does not include the later visits, pixel data,
separate studies or all optional fits shown here.
