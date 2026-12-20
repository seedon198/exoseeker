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

## GitHub handoff

Use the [validation milestone](https://github.com/seedon198/exoseeker/milestone/1)
for scope and the [private project board](https://github.com/users/seedon198/projects/1)
for current status. Each new issue includes acceptance checks and evidence.
The [release history](../CHANGELOG.md) identifies the software under review.

| Priority | Work to pick up |
| --- | --- |
| [P1 · Review first](https://github.com/seedon198/exoseeker/issues?q=is%3Aissue+is%3Aopen+label%3AP1) | Resolve the [WASP-18 catalog conflict](https://github.com/seedon198/exoseeker/issues/1), verify [independent recovery](https://github.com/seedon198/exoseeker/issues/4) and preserve [calibration replay](https://github.com/seedon198/exoseeker/issues/9). Protect against [stale reviews](https://github.com/seedon198/exoseeker/issues/10), [stalled workers](https://github.com/seedon198/exoseeker/issues/11) and [nonphysical measurements](https://github.com/seedon198/exoseeker/issues/12). |
| [P2 · Engineering](https://github.com/seedon198/exoseeker/issues?q=is%3Aissue+is%3Aopen+label%3AP2+-label%3Ascience) | Test [service restarts](https://github.com/seedon198/exoseeker/issues/14), enforce [request limits](https://github.com/seedon198/exoseeker/issues/15), detect [archive replacements](https://github.com/seedon198/exoseeker/issues/16), [replay case evidence](https://github.com/seedon198/exoseeker/issues/17), protect [review notes](https://github.com/seedon198/exoseeker/issues/18), trace [signals across journals](https://github.com/seedon198/exoseeker/issues/19) and include [software credit in exports](https://github.com/seedon198/exoseeker/issues/27). |
| [P2 · Scientific validation](https://github.com/seedon198/exoseeker/issues?q=is%3Aissue+is%3Aopen+label%3AP2+label%3Ascience) | Explain [timing uncertainty](https://github.com/seedon198/exoseeker/issues/2), compare [matched trigger rates](https://github.com/seedon198/exoseeker/issues/5), [locate the eclipse](https://github.com/seedon198/exoseeker/issues/20), audit [catalog coverage](https://github.com/seedon198/exoseeker/issues/21) and measure [false positives after vetting](https://github.com/seedon198/exoseeker/issues/22). |
| [P3 · Experiments and scale](https://github.com/seedon198/exoseeker/issues?q=is%3Aissue+is%3Aopen+label%3AP3) | Test [period checkpoints](https://github.com/seedon198/exoseeker/issues/23), [combined sectors](https://github.com/seedon198/exoseeker/issues/24), [iterative stopping](https://github.com/seedon198/exoseeker/issues/25) and [single events near gaps](https://github.com/seedon198/exoseeker/issues/26). |

Review [the dependency update](https://github.com/seedon198/exoseeker/pull/3)
against the calibration source and lock digests before merging. The remaining
P1 [48-hour test](https://github.com/seedon198/exoseeker/issues/13) requires
an authorized restart. Keep both services stopped until then.

## Next session

1. Both Mac services were stopped by request on 2026-12-20 UTC.
   Leave them stopped unless the owner requests a restart. A later
   login can reload the installed agents. Inspect the [deployment log](implementation_status.md), `git status`,
   `.venv/bin/exoseeker status`, `PYTHONPATH=src .venv/bin/exoseeker verify` and
   `.venv/bin/exoseeker soak`. Check [System](http://127.0.0.1:8766/#system)
   for backup capacity, audit alerts, gaps, retry state and recent events.
   Run `.venv/bin/python -m scripts.readiness --root data --shape-study results/blind`
   when the private study is present. Inspect the
   [validation plan](return_visit.md). A zero exit code reports integrity only.
   Never reinstall packages while a worker is running. A restored copy
   selected with `--root` is the test environment. Preserve a separate
   copy of the git history and verified backups on independent storage.
   The [tested private kit](recovery.md#private-migration-kit) captures
   82 jobs. The scheduled directory has eight remaining slots as of the
   December 20 00:52 UTC backup. See [archive procedure](recovery.md#filing-older-local-copies). Use the [external disk checker](budgets.md)
   when an independent volume is available. Never erase an unarchived copy.
2. The [4,638 paired trials](calibration.md) and final snapshot check
   are complete. The methods had different control trigger rates. Keep
   the frozen results and design a prospective comparison on independent
   hosts. Avoid refitting thresholds on either evaluation set.
3. Run `.venv/bin/python -m scripts.stability --root data --backup-dir backups`
   and read the [recording limits](stability.md). The deliberate worker stop ended the earlier
   sampling interval. A clean 48-hour interval needs a new run. Inspect the first full sampling window beginning in the 18:18 UTC slot
   on 2026-12-19. Review health, events, backup verification, CPU and storage
   behavior, continued archive polling and service restarts together. Missing
   samples count as gaps. A service restart was deliberate during maintenance.
   Further physical reboot and outage tests require a safe maintenance plan.
4. Treat the [pilot](benchmark_pilot.md) as spent. Keep both
   [binary errors](pilot_diagnostics.md) in the original results. The
   [iterative](multi.md) and [single-event](single.md) hosts are selected
   development controls. Apply the [host exclusion checks](partitions.md)
   to any new proposal. The [12 new hosts](prospective.md) used to assess
   a secondary warning are also spent. The rule failed. The next
   [24 shape controls](blind_vetting.md) met a narrow warning criterion
   with five unflagged matched binaries. The 57 reserved TICs cannot
   contribute fresh evaluation outcomes. Use
   `.venv/bin/python -m scripts.next_partition` for the next proposal. Design new held-out populations and independently
   verify labels. Address [open issues](known_issues.md), [conflicting
   catalog evidence](catalogs.md) and [unresolved blending](pixels.md).
5. Review [the security audit](advisories.md) and the tested
   [staging procedure](installation.md#isolated-operations-environment).
   Check the [pinned dashboard release](operations.md#dashboard-release-on-this-mac)
   separately from the worker. Rehearse recovery with annotated cases on
   a private restore. Plan an external evidence protocol and identifier
   mapping before adapting run-level journals to candidates. Resolve
   stale timing projections independently. Keep external stages locked.
   Keep historical evidence reproducible. Any live service migration
   must preserve the independent study files and the current store.
6. Before any search campaign, complete the [feasibility review](../research/feasibility_report.md),
   freeze a campaign specification and resource limits, meet scientific and
   operational gates, and obtain explicit owner approval. Never treat
   overnight autonomy or a passing test suite as permission to launch.
