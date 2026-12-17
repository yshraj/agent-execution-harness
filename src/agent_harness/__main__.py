"""CLI: python -m agent_harness {demo,scenarios,check-policy}"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .policy import Policy, PolicyError
from .scenarios import SCENARIOS, TITLES, default_policy_path, run_scenario


def _demo(args: argparse.Namespace) -> int:
    nums = [args.scenario] if args.scenario else list(SCENARIOS)
    policy = Path(args.policy) if args.policy else default_policy_path()
    try:
        Policy.from_file(policy)
    except PolicyError as exc:
        print(f"policy error: {exc}", file=sys.stderr)
        return 2
    reports = [run_scenario(n, policy) for n in nums]
    if args.json:
        out = [{"scenario": r.number, "title": r.title, "passed": r.passed,
                "audit": [e.model_dump(mode="json") for e in r.harness.audit_log]} for r in reports]
        print(json.dumps(out, indent=2))
    else:
        for r in reports:
            print(f"\n=== Scenario {r.number}: {r.title} ===")
            for s in r.steps:
                mark = "PASS" if s.ok else "FAIL"
                print(f"  [{mark}] {s.description}\n         expected: {s.expected}\n         actual:   {s.actual}")
                if s.result and not s.result.allowed:
                    print(f"         reason:   {s.result.reason}")
            if args.audit:
                print("  -- audit log --")
                for e in r.harness.audit_log:
                    print(f"  {e.timestamp:%H:%M:%S} {e.agent_id:<17} {e.tool:<16} {e.decision:<5} "
                          f"{e.status.value:<8} {e.stage.value if e.stage else '-':<15} {e.reason}")
        total = sum(len(r.steps) for r in reports)
        good = sum(s.ok for r in reports for s in r.steps)
        print(f"\nSummary: {good}/{total} expectations met across {len(reports)} scenario(s).")
    return 0 if all(r.passed for r in reports) else 1


def _scenarios(_: argparse.Namespace) -> int:
    for n in SCENARIOS:
        print(f"{n}: {TITLES[n]}")
    return 0


def _check_policy(args: argparse.Namespace) -> int:
    try:
        p = Policy.from_file(args.path)
    except PolicyError as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 2
    print(f"OK: {len(p.roles)} roles, {len(p.agents)} agents")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="agent_harness", description="Secure agent execution harness demo")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="run the six security scenarios")
    d.add_argument("--scenario", type=int, choices=list(SCENARIOS))
    d.add_argument("--policy", help="policy JSON (default: policies/default.json)")
    d.add_argument("--audit", action="store_true", help="print the audit log per scenario")
    d.add_argument("--json", action="store_true", help="machine-readable output with audit logs")
    d.set_defaults(fn=_demo)
    sub.add_parser("scenarios", help="list scenarios").set_defaults(fn=_scenarios)
    c = sub.add_parser("check-policy", help="validate a policy file")
    c.add_argument("path")
    c.set_defaults(fn=_check_policy)
    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
