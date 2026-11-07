"""End-to-end platform usage with injected model replies and temporary cases."""

import json
from pathlib import Path

from evals.choose_node import run_cases as run_choose_cases
from evals.choose_node.dataset import load_cases as load_choose_cases
from evals.common.node_case import NodeCase, NodeModelOutput
from evals.judge_node import run_cases as run_judge_cases
from evals.judge_node.dataset import load_cases as load_judge_cases


def _case(node: str, case_id: str, label: dict[str, object]) -> dict[str, object]:
    return {
        "case_id": case_id,
        "node": node,
        "tier": "short",
        "layer": "task",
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
        "keys": ["a", "up"] if node == "choose" else [],
        "baseline_output": "historical output",
        "label": label,
        "label_review": {
            "status": "confirmed",
            "reviewed_at": "2026-11-07T12:00:00Z",
            "evidence": [
                {"field": "trace.result", "quote": "mechanical evidence", "phase": "post_call"}
            ],
            "note": "confirmed",
        },
        "tags": ["example"],
    }


def _write_case(dataset: Path, value: dict[str, object]) -> None:
    cases_dir = dataset / "cases"
    cases_dir.mkdir(parents=True, exist_ok=True)
    (cases_dir / f"{value['case_id']}.json").write_text(
        json.dumps(value, ensure_ascii=False), encoding="utf-8"
    )


def test_choose_runner_loads_calls_scores_and_summarizes_repeats(tmp_path: Path) -> None:
    dataset = tmp_path / "choose"
    _write_case(
        dataset,
        _case(
            "choose",
            "choose-one",
            {"rule": "forbid", "patterns": [{"kind": "key", "key": "a"}]},
        ),
    )
    calls: list[tuple[str, bool]] = []

    def invoke(case: NodeCase, model: str, thinking: bool) -> NodeModelOutput:
        calls.append((model, thinking))
        if len(calls) == 2:
            return NodeModelOutput(
                error_type="ParseFailure", error="invalid response", parse_failure=True
            )
        return NodeModelOutput.model_validate(
            {"action": {"script": {"name": "walk_to", "args": {"x": 3, "y": 4}}, "sequence": []}}
        )

    cases = load_choose_cases(dataset)

    batch = run_choose_cases(cases, ["model-a"], 2, False, [], invoke)

    assert len(calls) == 2
    assert len(batch.test_cases) == 2
    assert batch.summary.by_case_model[0].rule_pass == 0.5
    assert batch.summary.by_case_model[0].parse_failures == 1
    assert batch.test_cases[0].input == "Frozen prompt"


def test_judge_runner_loads_calls_scores_and_summarizes_by_layer(tmp_path: Path) -> None:
    dataset = tmp_path / "judge"
    _write_case(
        dataset,
        _case(
            "judge",
            "judge-one",
            {
                "expected_decision": "continue",
                "error_type": "correct",
                "basis": "The task remains mechanically incomplete.",
            },
        ),
    )
    calls: list[str] = []

    def invoke(case: NodeCase, model: str, thinking: bool) -> NodeModelOutput:
        calls.append(case.case_id)
        return NodeModelOutput(decision="continue")

    cases = load_judge_cases(dataset)

    batch = run_judge_cases(cases, ["model-a"], 2, False, [], invoke)

    assert calls == ["judge-one", "judge-one"]
    assert len(batch.test_cases) == 2
    assert batch.summary.by_model[0].decision_match == 1.0
    assert batch.summary.by_model_and_layer[0].layer == "task"
