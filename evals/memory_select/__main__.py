"""Run the approved PC0a trial, a confirmed full run, or compare two reports."""

import argparse
from math import isfinite
from pathlib import Path

from .cost import CNY_PER_USD
from .report import SelectionReport, compare_reports
from .run import LiveSettings, run_live

WORKTREE = Path(__file__).resolve().parents[2]
PROJECT = WORKTREE.parent.parent if WORKTREE.parent.name == ".worktrees" else WORKTREE
DATASET = WORKTREE / "evals/dataset/memory_select/v20261126_1203"


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("trial")
    full = commands.add_parser("full")
    full.add_argument("--confirmed-by-user", action="store_true", required=True)
    full.add_argument("--budget-cny", type=float, required=True)
    compare = commands.add_parser("compare")
    compare.add_argument("left", type=Path)
    compare.add_argument("right", type=Path)
    args = parser.parse_args(argv)
    if args.command == "full" and (not isfinite(args.budget_cny) or args.budget_cny <= 0):
        parser.error("--budget-cny must be finite and positive")
    return args


def main(argv: list[str] | None = None) -> int:
    """Validate command authorization before starting any service."""
    args = _arguments(argv)
    if args.command == "compare":
        reports = [
            SelectionReport.model_validate_json(path.read_bytes())
            for path in (args.left, args.right)
        ]
        for report in compare_reports(*reports):
            print(report.model_dump_json(include={"header", "metrics", "fault_rate"}, indent=2))
        return 0
    trial = args.command == "trial"
    budget = 5 / CNY_PER_USD if trial else args.budget_cny / CNY_PER_USD
    output = WORKTREE / ".tmp" / "pc0" / args.command
    report = run_live(
        LiveSettings(
            dataset=DATASET,
            base_config=WORKTREE / "memlab_service.yaml",
            output=output,
            memlab=PROJECT.parent / "memlab/.venv/Scripts/memlab.exe",
            dotenv=PROJECT / ".env",
            service_limit_usd=0.65 if trial else budget * 0.94,
            runner_limit_usd=0.69 if trial else budget * 0.99,
            trial=trial,
        )
    )
    print(output / "report.json")
    if report.stop_reason:
        print(report.stop_reason)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
