"""Exclude opened validation cohorts while preserving the original split checker."""

import argparse
import hashlib
import json
from pathlib import Path

from experiments import partitions as original

SCHEMA = "exoseeker.validation_splits.v2"
# Chronological, append-only. The split pins its protocol and preceding history.
OPENED = (
    ("prospective", "2d0a8485bffdd20f14ac79998034480fff178c8d63663607b37951a35044d111"),
    ("blind", "ec5d9cfd8e2961c704a2d30eaa52553ec8525c014cba7180f271be7399861fd9"),
)


def _check(plan, protocol, strict, root, base, digest, excluded):
    if not isinstance(plan, dict) or plan.get("schema") != SCHEMA:
        raise ValueError("Use a new v2 proposal")
    if plan.get("history_sha256") != digest:
        raise ValueError("Stale partition history")
    # Only this transient copy uses the historical schema for shared input checks.
    report = original.validate(
        plan | dict(schema="exoseeker.validation_splits.v1", history_sha256=base),
        protocol=protocol,
        require_frozen=strict,
        root=root,
    )
    for part in original.PARTS:
        for row in plan[part]:
            for key in original.identifiers(row):
                if key in excluded:
                    raise ValueError(f"{part} overlaps {excluded[key]} via {key}")
    return report


def history(root=original.ROOT):
    excluded, reserved, base = original.history(root)
    digest = base
    for i, (study, pin) in enumerate(OPENED):
        plan = original.load(root / "config" / f"{study}_splits.json", pin)
        protocol = (root / "config" / f"{study}.json").read_bytes()
        if i == 0:
            original.validate(plan, protocol=protocol, require_frozen=True, root=root)
        else:
            _check(plan, protocol, True, root, base, digest, excluded)
        for part in original.PARTS:
            label = f"{study}_{part}"
            for row in plan[part]:
                reserved.setdefault(label, []).extend(row["tics"])
                for key in original.identifiers(row):
                    excluded[key] = label
        digest = hashlib.sha256(bytes.fromhex(digest) + bytes.fromhex(pin)).hexdigest()
    return excluded, reserved, digest


def template():
    return dict(
        schema=SCHEMA,
        state="draft",
        history_sha256=history()[2],
        seed=None,
        protocol_sha256=None,
        development=[],
        calibration=[],
        evaluation=[],
    )


def validate(plan, *, protocol=None, require_frozen=False, root=original.ROOT):
    keys, reserved, digest = history(root)
    base = original.history(root)[2]
    report = _check(plan, protocol, require_frozen, root, base, digest, keys)
    return report | dict(history_sha256=digest, reserved=reserved)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("proposal", type=Path, nargs="?")
    p.add_argument("--protocol", type=Path)
    p.add_argument("--require-frozen", action="store_true")
    p.add_argument("--template", action="store_true")
    args = p.parse_args()
    if args.template and (args.proposal or args.protocol or args.require_frozen):
        p.error("--template takes no other arguments")
    try:
        plan = original.load(args.proposal) if args.proposal else template()
        result = (
            plan
            if args.template
            else validate(
                plan,
                protocol=args.protocol and args.protocol.read_bytes(),
                require_frozen=args.require_frozen,
            )
        )
    except (KeyError, TypeError, OSError, ValueError) as exc:
        p.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
