"""Run the approved PC0a trial, a confirmed full run, or compare two reports."""

import argparse
from hashlib import sha256
from math import isfinite
from pathlib import Path

import yaml

from .cost import CNY_PER_USD
from .report import SelectionReport, compare_reports
from .run import MODEL, LiveSettings, run_live
from .schemas import MemlabConfigValue

WORKTREE = Path(__file__).resolve().parents[2]
PROJECT = WORKTREE.parent.parent if WORKTREE.parent.name == ".worktrees" else WORKTREE
DATASET = WORKTREE / "evals/dataset/memory_select/v20261126_1203"


def _read_memlab_config(path: Path) -> dict[str, MemlabConfigValue]:
    """Validate a selected service YAML and record its source identity and effective settings."""
    try:
        source = path.read_bytes()
        document = yaml.safe_load(source)
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as error:
        raise ValueError(f"cannot read or parse Memlab config {path.name}") from error
    if not isinstance(document, dict) or not all(isinstance(key, str) for key in document):
        raise ValueError(f"Memlab config {path.name} must have a mapping at its root")
    sections = tuple(document.get(name, {}) for name in ("domain", "llm", "search", "agent"))
    if "domain" not in document or not all(isinstance(section, dict) for section in sections):
        raise ValueError(f"Memlab config {path.name} has an invalid service section")
    domain, llm, search, agent = sections
    index_depth = domain.get("index_depth", 2)
    inject_index = agent.get("inject_index", False)
    search_enabled = search.get("enabled", True)
    if (
        type(index_depth) is not int
        or index_depth < 1
        or type(inject_index) is not bool
        or type(search_enabled) is not bool
        or llm.get("model", MODEL) != MODEL
        or search_enabled
    ):
        raise ValueError(f"Memlab config {path.name} violates the PC0 service settings")
    return {
        "source_file": path.name,
        "source_sha256": sha256(source).hexdigest(),
        "domain.index_depth": index_depth,
        "agent.inject_index": inject_index,
        "search.enabled": search_enabled,
    }


def _arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    trial = commands.add_parser("trial")
    trial.add_argument("--memlab-config", type=Path)
    full = commands.add_parser("full")
    full.add_argument("--confirmed-by-user", action="store_true", required=True)
    full.add_argument("--budget-cny", type=float, required=True)
    full.add_argument("--memlab-config", type=Path)
    compare = commands.add_parser("compare")
    compare.add_argument("left", type=Path)
    compare.add_argument("right", type=Path)
    args = parser.parse_args(argv)
    if args.command == "full" and (not isfinite(args.budget_cny) or args.budget_cny <= 0):
        parser.error("--budget-cny must be finite and positive")
    if args.command in {"trial", "full"}:
        selected = args.memlab_config or Path("memlab_service.yaml")
        args.memlab_config = (selected if selected.is_absolute() else WORKTREE / selected).resolve()
        try:
            args.memlab_config_metadata = _read_memlab_config(args.memlab_config)
        except ValueError as error:
            parser.error(str(error))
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
            base_config=args.memlab_config,
            output=output,
            memlab=PROJECT.parent / "memlab/.venv/Scripts/memlab.exe",
            dotenv=PROJECT / ".env",
            service_limit_usd=0.65 if trial else budget * 0.94,
            runner_limit_usd=0.69 if trial else budget * 0.99,
            trial=trial,
            memlab_config=args.memlab_config_metadata,
        )
    )
    print(output / "report.json")
    if report.stop_reason:
        print(report.stop_reason)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
