"""Load only confirmed choose-node cases from one frozen dataset version."""

from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError

from evals.common.node_case import NodeCase

DEFAULT_DATASET = Path(__file__).resolve().parent / "v20261107_pilot"


class ChooseNodeDatasetError(FileNotFoundError):
    """The choose-node dataset directory or case files are missing."""


def load_cases(dataset_dir: Path | None = None) -> list[NodeCase]:
    """Load confirmed cases and reject duplicate IDs or invalid case envelopes."""
    root = dataset_dir or DEFAULT_DATASET
    cases_dir = root / "cases"
    if not cases_dir.is_dir():
        raise ChooseNodeDatasetError(
            f"choose_node dataset not found: {cases_dir} (expected cases/*.json)"
        )
    paths = sorted(cases_dir.glob("*.json"))
    if not paths:
        raise ChooseNodeDatasetError(f"choose_node dataset has no case files: {cases_dir}")

    cases: list[NodeCase] = []
    seen_ids: set[str] = set()
    for path in paths:
        try:
            case = NodeCase.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValidationError) as exc:
            raise ChooseNodeDatasetError(f"invalid choose_node case {path}: {exc}") from exc
        if case.node != "choose":
            raise ChooseNodeDatasetError(f"choose_node case has node={case.node!r}: {path}")
        if case.case_id in seen_ids:
            raise ChooseNodeDatasetError(f"duplicate choose_node case_id {case.case_id!r}")
        seen_ids.add(case.case_id)
        if case.label_review.status == "confirmed":
            case.assert_prompt_is_unleaked()
            cases.append(case)
    return cases


__all__ = ["ChooseNodeDatasetError", "DEFAULT_DATASET", "load_cases"]
