"""Usage examples for loading confirmed choose and judge cases from a dataset."""

import json
from pathlib import Path

import pytest

from evals.choose_node.dataset import ChooseNodeDatasetError
from evals.choose_node.dataset import load_cases as load_choose_cases
from evals.judge_node.dataset import JudgeNodeDatasetError
from evals.judge_node.dataset import load_cases as load_judge_cases


def _case(node: str, status: str, case_id: str) -> dict[str, object]:
    label: dict[str, object]
    layer = "task"
    if node == "choose":
        label = {"rule": "forbid", "patterns": [{"kind": "key", "key": "a"}]}
    else:
        label = {
            "expected_decision": "continue",
            "error_type": "correct",
            "basis": "The task remains mechanically incomplete.",
        }
    return {
        "case_id": case_id,
        "node": node,
        "tier": "short",
        "layer": layer,
        "source": {
            "baseline": "Short 2026-11-07",
            "sample_id": "example",
            "time_index": 1,
            "run_id": "run-1",
            "task_id": "task-1",
            "trace_uuid": "trace-1",
            "trace_seq": 7,
            "trace_file": "trace/trace-1.json",
        },
        "prompt": {"task": node, "version": "v1", "hash": "hash", "text": "Frozen prompt"},
        "prompt_origin": "baseline_871",
        "images": [],
        "scene": "walk" if node == "choose" else None,
        "keys": ["a"] if node == "choose" else [],
        "baseline_output": "historical output",
        "label": label,
        "label_review": {
            "status": status,
            "reviewed_at": "2026-11-07T12:00:00Z",
            "evidence": [
                {"field": "trace.result", "quote": "mechanical evidence", "phase": "post_call"}
            ],
            "note": "reviewed",
        },
        "tags": ["example"],
    }


def _write_case(dataset: Path, value: dict[str, object]) -> None:
    cases_dir = dataset / "cases"
    cases_dir.mkdir(parents=True, exist_ok=True)
    name = str(value["case_id"])
    (cases_dir / f"{name}.json").write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def test_choose_loader_returns_only_confirmed_cases(tmp_path: Path) -> None:
    _write_case(tmp_path, _case("choose", "confirmed", "choose-confirmed"))
    _write_case(tmp_path, _case("choose", "pending", "choose-pending"))

    cases = load_choose_cases(tmp_path)

    assert [case.case_id for case in cases] == ["choose-confirmed"]


def test_judge_loader_returns_only_confirmed_cases(tmp_path: Path) -> None:
    _write_case(tmp_path, _case("judge", "confirmed", "judge-confirmed"))
    _write_case(tmp_path, _case("judge", "rejected", "judge-rejected"))

    cases = load_judge_cases(tmp_path)

    assert [case.case_id for case in cases] == ["judge-confirmed"]


def test_missing_choose_dataset_raises_a_named_error(tmp_path: Path) -> None:
    with pytest.raises(ChooseNodeDatasetError, match="choose_node dataset not found"):
        load_choose_cases(tmp_path / "missing")


def test_missing_judge_dataset_raises_a_named_error(tmp_path: Path) -> None:
    with pytest.raises(JudgeNodeDatasetError, match="judge_node dataset not found"):
        load_judge_cases(tmp_path / "missing")
