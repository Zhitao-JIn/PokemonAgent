"""Usage examples for freezing reviewed node candidates and smoke-running the frozen pilot sets."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from evals.choose_node.__main__ import run_cases as run_choose_cases
from evals.choose_node.dataset import load_cases as load_choose_cases
from evals.choose_node.dataset.build.freeze import DATASET_DIR as CHOOSE_DIR
from evals.common.node_case import NodeCase, NodeModelOutput
from evals.common.node_freeze import VERSION, freeze_node
from evals.judge_node.__main__ import run_cases as run_judge_cases
from evals.judge_node.dataset import load_cases as load_judge_cases
from evals.judge_node.dataset.build.freeze import DATASET_DIR as JUDGE_DIR


def _candidate(node: str, case_id: str) -> dict[str, object]:
    label: dict[str, object] = (
        {"rule": "forbid", "patterns": [{"kind": "key", "key": "a"}]}
        if node == "choose"
        else {"expected_decision": "continue", "error_type": "correct", "basis": "still open"}
    )
    case = {
        "case_id": case_id,
        "node": node,
        "tier": "short",
        "layer": "task",
        "source": {
            "baseline": "Short",
            "sample_id": "s",
            "time_index": 1,
            "run_id": "r",
            "task_id": "t",
            "trace_uuid": "u",
            "trace_seq": 1,
            "trace_file": "trace/u.json",
        },
        "prompt": {"task": node, "version": "v1", "hash": "h", "text": "Frozen prompt"},
        "prompt_origin": "baseline_871",
        "images": [],
        "scene": None,
        "keys": [],
        "baseline_output": "OUTPUT",
        "label": label,
        "label_review": {"status": "pending", "reviewed_at": "", "evidence": [], "note": ""},
        "tags": [],
    }
    return {"case": case, "rule_id": "C0"}


def _write(tmp_path: Path, node: str, decisions: dict[str, str]) -> tuple[Path, Path]:
    candidates = tmp_path / "candidates"
    candidates.mkdir()
    ids = [f"x_{node}_{name}" for name in ("one", "two", "three")]
    (candidates / f"{node}.jsonl").write_text(
        "\n".join(json.dumps(_candidate(node, i)) for i in ids), encoding="utf-8"
    )
    review = tmp_path / "review_result.json"
    review.write_text(
        json.dumps({"decisions": decisions, "notes": {k: "n" for k in decisions}}),
        encoding="utf-8",
    )
    return candidates, review


def test_freeze_writes_only_confirmed_cases_and_a_deterministic_manifest(tmp_path: Path) -> None:
    decisions = {
        "x_choose_one": "confirmed",
        "x_choose_two": "rejected",
        "x_choose_three": "rejected",
    }
    candidates, review = _write(tmp_path, "choose", decisions)
    out = tmp_path / "dataset"

    manifest = freeze_node("choose", out, candidates, review)
    first = (out / VERSION / "manifest.json").read_text(encoding="utf-8")
    freeze_node("choose", out, candidates, review)

    assert manifest["count"] == 1
    assert manifest["exclusions"]["rejected"] == 2
    assert [p.name for p in (out / VERSION / "cases").glob("*.json")] == ["x_choose_one.json"]
    assert (out / VERSION / "manifest.json").read_text(encoding="utf-8") == first
    assert load_choose_cases(out / VERSION)[0].label_review.status == "confirmed"


def test_freeze_fails_fast_when_a_confirmed_case_id_is_not_a_candidate(tmp_path: Path) -> None:
    candidates, review = _write(tmp_path, "judge", {"x_judge_missing": "confirmed"})

    with pytest.raises(ValueError, match="x_judge_missing"):
        freeze_node("judge", tmp_path / "dataset", candidates, review)


def test_frozen_pilot_sets_load_and_run_through_both_runners_with_a_stub() -> None:
    choose = load_choose_cases(CHOOSE_DIR / VERSION)
    judge = load_judge_cases(JUDGE_DIR / VERSION)

    def choose_stub(case: NodeCase, model: str, thinking: bool) -> NodeModelOutput:
        return NodeModelOutput.model_validate({"action": {"sequence": [{"name": "b"}]}})

    def judge_stub(case: NodeCase, model: str, thinking: bool) -> NodeModelOutput:
        return NodeModelOutput(decision="continue")

    choose_batch = run_choose_cases(choose, ["stub"], 1, False, [], choose_stub)
    judge_batch = run_judge_cases(judge, ["stub"], 1, False, [], judge_stub)

    assert (len(choose), len(judge)) == (7, 15)
    assert len(choose_batch.test_cases) == 7
    assert len(judge_batch.test_cases) == 15
