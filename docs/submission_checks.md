# Evidence checklist and timing illustrations

The local checklist inspects one completed TESS development report and its
attached evidence. It reads no researcher notes, makes no network request
and has no release action. **Every control remains blocked from submission
as a new candidate.** The checklist states describe individual pieces of
evidence. A present measurement can still be biased. Missing means
undocumented here. Review indicates a limitation requiring interpretation.
Blocked records a reason to stop. No combination constitutes confirmation,
a novelty assessment, an endorsement or permission to publish.

## ExoFOP requirements

Checked the [ExoFOP announcement of 2026-08-19](https://exofop.ipac.caltech.edu/tess/)
and [candidate guidelines](https://exofop.ipac.caltech.edu/tess/candidate_help.php)
on 2026-12-20 UTC. Recheck the live policy before any outside action.

* The standard route requires publication in an online-accessible refereed
  journal, the paper URL and approved upload access. The limited Research
  Notes of the AAS route requires previously refereed detection and vetting
  methods cited by the note. ExoFOP warns that RNAAS has stopped accepting
  routine open-data transit-search notes. No eligibility is inferred.
* ExoFOP lists at least two positive values among period in days, midpoint
  in BJD and depth in ppm. TOI working-group consideration requires all
  three plus a positive duration. A fitted BLS box width can differ from
  a physical contact duration. ExoSeeker displays hours, gives the BJD time
  scale explicitly and multiplies percentage depths and errors by 10,000.
* Review candidates, TOIs, confirmed planets, harmonics, aliases and
  published work before proposing anything new. Related ephemerides may
  belong on an existing object. Supporting files such as fitted light curves
  need the matching tag. The [five local sources](catalogs.md) have
  incomplete coverage. A dated snapshot does not certify freshness.
  Publication, upload permission, independent follow-up and owner approval
  cannot be inferred from this report.

## How the illustrative intervals are constructed

For these controls only, require a completed, [recovered planet](scientific_methods.md)
at unit period ratio, agreement with the pinned reference under the original
test, consistent TIC and sky coordinates, physically plausible measurements,
a period in the BLS grid, three or more supported windows, no BLS warnings,
TLS timing agreement and a dated five-source check with direct planet
overlap. A harmonic overlap or conflicting catalog labels suppresses the
table. These conservative display rules have no role in scientific selection.
Both searches use shared data. Their agreement can preserve the same alias.
Sample counts establish coverage alone.

1. Interpret the assessment instant as Unix seconds UTC. Use the locked
   ERFA routines for UTC to TAI to TT to TDB and Earth barycentric
   position. Add the projected light time toward the FITS RA and Dec,
   treating the source as distant and fixed. The boundary approximates
   arrival at the barycentre for an observer at Earth's centre. The
   calculation uses the bundled leap-second table, with no online updates.
   Future leap seconds and target motion need review. Compare the
   [Astropy barycentric correction example](https://docs.astropy.org/en/stable/time/index.html#barycentric-and-heliocentric-light-travel-time-corrections).
2. The [TESS time convention](https://heasarc.gsfc.nasa.gov/docs/tess/Target-Pixel-File-Tutorial.html)
   gives BJD TDB = BTJD + 2,457,000. Apply this offset only to the
   sampled-event BTJD values. The saved BLS epoch is already full BJD TDB.
   Require ordered event centres within 10⁻⁷ d of the stored linear model
   to catch a unit mismatch or inconsistent record. This tolerance is
   numerical, with no scientific precision implied.
3. For integer cycle n relative to the BLS epoch, use centre = epoch + n ×
   period. Start and end are the centre minus and plus the BLS width in
   hours divided by 48, in days. Show three complete intervals starting
   strictly after the assessment boundary. The widths represent the
   fitted boxes. No error padding, observing-site UTC conversion, target
   visibility or scheduling recommendation is provided.
4. Mark extrapolation stale once time since the last sampled centre exceeds
   the measured baseline. This is a display heuristic. Compare the first
   projected centre with the pinned linear reference by matching its nearest
   cycle at the BLS epoch and advancing both by the same number of cycles.
   The absolute difference between models diagnoses sensitivity. It gives
   no bound on prediction error. The formal depth error excludes correlated
   noise. The BLS report lacks period, epoch and width uncertainties.
   [Separate fit intervals](fits.md) are conditional and cannot be
   transferred to BLS. A new timing fit with covariance, timing-variation
   tests and independent observations is necessary for planning.

## Checks run on 2026-12-20 UTC

The source module was exercised on a read-only loopback snapshot of all
nine reports, with assessment time fixed at 2026-12-20 01:10:00 UTC
(1797729000). All nine had submission blockers. Four WASP-18 b reports
had [conflicting labels](catalogs.md). Three were binary controls. None
of these seven displayed intervals. Only the two WASP-4 b reports showed
three illustrative intervals each. Both were marked stale.

| WASP-4 b sector | First cycle | First BLS centre (BJD TDB) | Difference from pinned linear reference (h) |
| --- | ---: | ---: | ---: |
| 2 | 2272 | 2461395.529847 | 2.85 |
| 28 | 1743 | 2461395.481908 | 4.00 |

Both differences exceed the 1.8 h BLS width. The model comparison gives
no measurement of orbital evolution. Published timing variations in this
system warrant separate investigation, as described in
[Southworth et al. 2019](https://academic.oup.com/mnras/article/490/3/4230/5571839).
All external sources above were accessed on 2026-12-20 UTC.

The first replay check compared a stored floating-point width of
1.7999999999999998 hours to 1.8 using exact equality and failed. A
tolerance-based comparison and deterministic replay passed on all nine
records. The scientific measurements were unchanged.

All 33 offline tests passed. Run them with
`PYTHONPATH=src .venv/bin/python -m pytest -q tests/test_submission_checks.py`.
The in-memory fixtures are synthetic. The geocentric boundary check compares
against Astropy with its network updates disabled. Both implementations use
ERFA, so this checks arithmetic and conventions with a shared ephemeris.
