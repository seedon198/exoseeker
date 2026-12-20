# Independent host partitions

**Updated 2026-12-20 UTC.** The [pilot](benchmark_pilot.md)
matched 6/6 planet ephemerides. One matched binary escaped the flags and a
second binary remained unresolved. Those hosts have been inspected. The
[paired trials](paired_trials.md) and [calibration](calibration.md) reuse
two development stars. Independent random draws on those stars cannot
establish performance on unseen hosts. The [multi-planet](multi.md) and
[single-event](single.md) examples each use one selected system.
The [prospective comparisons](../research/feasibility_report.md) still
need independent samples, matched trigger rates and adequate power.

## Future studies

Use the [v2 checker](../scripts/next_partition.py) for all new proposals.
The [prospective diagnostic study](prospective.md) opened four calibration
and eight evaluation hosts. All 12 are now excluded, including their
[listed aliases and Gaia IDs](../config/prospective_splits.json). The
[primary-shape study](../config/blind_splits.json) then opened eight
calibration and sixteen evaluation targets. All are reserved, even when
a target lacks enough samples for a score. The current exclusion set
contains **57 TICs**, comprising 56 study targets and one catalog
exclusion. Missing Gaia identifiers on binary controls leave residual
uncertainty about aliases. The checker validates the new split against
the 33-identifier history before appending it. Submitting that original
split as a new proposal now fails the stale-history check. This local check reads files only.

```sh
.venv/bin/python -m scripts.next_partition
.venv/bin/python -m scripts.next_partition --template
.venv/bin/python -m pytest -q tests/test_partitions.py
```

Save the printed v2 template to a new versioned proposal file. Its
history digest binds the original exclusions and each subsequent opened
split in chronological order. The checker rejects stale digests.
Use one row per connected host group in exactly one of `development`,
`calibration` or `evaluation`. Existing reserved hosts are implicit and
must stay out of all three **new** lists. Include all three keys per row.

| Field | Required representation |
| --- | --- |
| tics | Nonempty list of positive integer TIC IDs, including linked targets sharing an aperture or physical source. |
| gaia_dr3 | List of decimal strings preserving full Gaia DR3 source IDs. Use an empty list when unknown. |
| aliases | Distinct host names, one per normalized form. Use an empty list when unknown. Keep TIC and Gaia IDs in their typed fields. |

Record a nonnegative integer `seed` for the actual split design. Hash the
exact bytes of the completed protocol using SHA-256 and set
`protocol_sha256`. Keep the protocol and proposal together in Git. Set
`state` to `frozen` before analysis and require a successful check.

```sh
.venv/bin/python -m scripts.next_partition /path/to/proposal.json \
  --require-frozen --protocol /path/to/protocol.md
```

The strict check requires both calibration and evaluation groups,
the current history digest and matching protocol bytes. It rejects
duplicate identifiers and collisions even within one partition. Review
the reported `tic_only_groups` separately. The check cannot verify
sampling, protocol quality, chronology, masking of labels or authorization.

## Preregistration template

| Record before opening photometry | Specify in the versioned protocol |
| --- | --- |
| Question and decision | Hypothesis, paired arms, target population, effect margin, endpoint, denominators, equivalence and impostor budgets, multiplicity rule and stopping criterion. |
| Frame and identity | UTC cutoff, catalog and product manifests with hashes, release policy, eligibility and exclusions, coordinate epochs, proper motion, blends, duplicate IDs and unresolved cases. |
| Sampling | Group before randomization. Record strata, allocation code, seed, inclusion probabilities, host weights and power simulation including calibration uncertainty and missing windows. All sectors, reductions, labels, transformations and injections for one group stay together. |
| Calibration | Freeze code, lock, full search grid, iteration limit, injection distribution, blinded recovery and alias rules. Choose thresholds on independent calibration hosts only, counting all passes and trials per host. |
| Evaluation | Freeze thresholds before opening evaluation. Record host-level uncertainty, sector dependence, attrition, unresolved signals, failure costs and sensitivity by stratum. Retire inspected groups before another comparison. |

Follow the [selection protocol](../research/target_selection_strategy.md).
A passed file check grants no acquisition or campaign permission.

## Reserved identities and limits

Ten pinned JSON inputs cover the [four controls](../src/exoseeker/controls.json),
[12 pilot hosts](../config/pilot.json), [TOI-270](../config/multi.json),
[TOI-2180](../config/single.json), [variable](../config/variable.json)
and [instrumental](../config/instrumental.json) controls. This gives 20
distinct study TICs. TIC 25155310 is a separate catalog exclusion for
the inspected WASP-126 identification. No photometric run is implied.

Additional exclusions use [catalog aliases](catalogs.md), provisional
[Gaia IDs](gaia.md), the dated PS and TOI CSVs pinned in the pilot and
TOI-270 designs, and four sources projected inside the [TIC 9054370
aperture](pixels.md). The local pixel JSON SHA-256 was
`096388fa68ec56ef7f08889c4e7921254efcbe90a474660f26be2992e49ace71`.
Projection raises a leakage concern without identifying the source.

The checker normalizes case, separators, common planet suffixes and TOI
components. Missing identifiers, other aliases, unresolved blends and
shared systematics can still cross partitions. Verify them before use.
For each new opened cohort, preserve its frozen `config/NAME.json`
protocol and `config/NAME_splits.json`. Append the study name and full
split-file SHA-256 to `OPENED` in the v2 checker before preparing a
subsequent study. The split already pins its protocol. The checker
replays the chain and rejects changed files or reused identities.
Each digest extends the previous one by hashing the previous digest
and the new split hash concatenated as binary bytes.

## Reproduce the original split

The [v1 checker](../experiments/partitions.py) and
[v1 template](../config/validation_splits.json) remain unchanged for
replaying the historical 21-TIC exclusion list. They predate the
additional 12 targets. Use this command only for historical verification.

```sh
.venv/bin/python -m experiments.partitions config/prospective_splits.json \
  --require-frozen --protocol config/prospective.json
```

The offline run on 2026-12-19 UTC passed 23 [tests](../tests/test_partitions.py).
The empty draft listed all 21 reserved TICs. Strict mode rejected it
with exit code 2. Synthetic identifiers were used only in software tests.
The expanded suite passed 26 tests after the 12-host retirement,
including v1 replay, exclusion through alternate names and Gaia IDs,
an appended temporary cohort and a corrupted manifest.
