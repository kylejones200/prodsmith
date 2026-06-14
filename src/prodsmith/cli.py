"""Command-line interface for ProdSmith.

Run `prodcheck <command> --help` for details on each subcommand.
"""

from __future__ import annotations

import argparse
from pathlib import Path


def _print_report(history_path: Path) -> None:
    from prodsmith.history import ProductionHistory
    from prodsmith.score import evaluate

    history = ProductionHistory.from_json(history_path)
    report = evaluate(history)

    print(f"\n{history_path.name}: API={history.api_number}, basin={history.basin}")
    print(f"Score: {report.score} / 100  [{report.tier}]")
    if report.flags:
        print("\nFlags:")
        for f in report.flags:
            print(f"  [{f.severity:8s}] {f.message}")
    else:
        print("\nFlags: none")

    print("\nWorkflow readiness:")
    for r in report.readiness:
        status = "ready" if r.ready else "not ready"
        print(f"  {r.workflow:25s} {r.score:3d}%  ({status})")

    print(f"\nRecommendation:\n  {report.recommendation}")


def _cmd_check(args: argparse.Namespace) -> None:
    _print_report(Path(args.history))


def _cmd_demo(_args: argparse.Namespace) -> None:
    from prodsmith.config import EXAMPLES_DIR

    for path in sorted(EXAMPLES_DIR.glob("*.json")):
        _print_report(path)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="prodcheck", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Score a production history from a JSON file")
    p_check.add_argument("history", help="Path to a production-history JSON file")
    p_check.set_defaults(func=_cmd_check)

    p_demo = sub.add_parser("demo", help="Run ProdSmith on the bundled example histories")
    p_demo.set_defaults(func=_cmd_demo)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
