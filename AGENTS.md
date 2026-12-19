# ExoSeeker working agreement

Before changing this project, read README.md, docs/implementation_status.md,
docs/known_issues.md, docs/decision_log.md and docs/next_steps.md. Check git
status. Preserve user changes. Record results, failed approaches, blockers,
assumptions and next actions after significant milestones. Commit small,
meaningful changes. Never commit credentials, operational state, large data or
generated reports. Development notes support future contributors. Runtime
recovery must work from durable machine state alone.

## Gates

* TESS only until scientifically validated. Phase 0 precedes campaigns. Keep
  work bounded to explicitly identified validation inputs. No broad search until
  the feasibility review AND a versioned campaign are approved by the owner,
  validation and acceptance gates pass and resource bounds are configured.
* Ask before spending, paid services, exceptionally large downloads,
  destructive changes, public release, external contact or submission.
* No operational dependency on agents, LLMs, commercial AI, subscriptions, an
  open terminal or a dashboard. Prefer simple local Python and statistical
  algorithms. Default to loopback only, validate external inputs, respect
  public archive policy, bound requests, storage and retries.
* Preserve original evidence, exact inputs or retrieval provenance, UTC
  timestamps, checksums, code/config/environment versions, random seeds,
  human notes and append-only evaluation history. Use atomic writes, SQLite
  transactions, leases, verified checkpoints and dependency-scoped reuse.
  Never silently replace evidence. Test restore, failure and restart paths.

## Scientific integrity

* Cite verifiable primary sources, dates, catalog snapshots and limitations.
  Never fabricate results, references or test passes. Treat missing checks as
  unknown. Absence from a list establishes neither search coverage nor novelty.
* Separate signals, transit-like events, candidates, potentially unreported
  candidates, vetted candidates and external confirmations. Never automatically
  confirm, claim novelty or publish. Report aliases, window effects, correlated
  noise, blending, selection effects and uncertainties. Preserve negative results.
* Keep injections and fixtures out of real signal records. Split benchmarks by
  host before fitting or tuning. Require positive controls, false-positive
  controls, injection recovery on real observations and held-out comparisons
  at matched false-positive rates. No claims of calibrated confidence from
  uncalibrated scores. Human review never gates the worker.
* Use the locked environment. Run offline tests and relevant real-data tests
  before claiming functionality. Document precisely what was and wasn't run.
