# Implementation roadmap and release gates

0. Verify sources, search coverage, competing methods, hypotheses and costs.
   Resolve open literature and archive questions before committing a population.
1. Establish reproducible local install, migration, leased queue and restart tests.
2. Pin small public control products, validate identity and checksums, then add
   incremental inventory polling with cursors, periodic reconciliation and
   immutable release tracking. No unrestricted crawler during validation.
3. Recover known ephemerides with BLS. Compare alternative detrenders, TLS,
   iterative and single-event searches on identical windows. Verify time systems.
4. Freeze host splits and labels, inject before detrending, evaluate recovery,
   contamination and compute cost with intervals on untouched hosts.
5. Validate EB, centroid, pixel and catalog vetting. Audit harmonic grouping,
   split/merge history and confidence calibration independently of novelty.
6. Exercise automatic new-sector handling, fairness, retry, resource and
   retention limits during a multi-day validation soak with forced interruptions.
7. Expand the local review UI after scientific validation. Preserve human
   decisions separately and support reproducible evidence exports.
8. Test service lifecycle on each supported OS, off-machine recovery, security
   and all 36 acceptance requirements. Record failures and unresolved risks.
9. Only after review and explicit owner approval of a concrete versioned
   campaign, enable bounded discovery. Never auto-publish or auto-confirm.

See implementation_status.md for current evidence and known_issues.md for gaps.

## Next session

First reproduce the [acceptance ledger](implementation_status.md) with the
locked install and existing store. Avoid a fresh download if hashes match.
Then diagnose the residual near 1.88375 d in the masked WASP-18 control
using window and flux spectra. Compare known-signal modeling with masking on
development hosts only. Preserve the original failed coverage results.
Before increasing the target count, pre-register host splits, expand the
impostor taxonomy and quantify the resource budget and required sample size.
Define the held-out evaluation once, separate from this exploratory work.
Address [open issues](known_issues.md) before any launch decision.
