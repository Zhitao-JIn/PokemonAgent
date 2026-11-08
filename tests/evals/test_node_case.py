"""Usage examples for the frozen NodeCase envelope and leakage contract."""

import pytest
from pydantic import ValidationError

from evals.common.node_case import ChooseLabel, NodeCase


def _case(prompt_text: str = "Frozen prompt only") -> NodeCase:
    return NodeCase.model_validate(
        {
            "case_id": "short_01_t1_choose_example",
            "node": "choose",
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
            "prompt": {"task": "choose", "version": "v1", "hash": "hash", "text": prompt_text},
            "prompt_origin": "baseline_871",
            "images": [],
            "scene": "walk",
            "keys": ["a", "up"],
            "baseline_output": "historical model output",
            "label": {"rule": "forbid", "patterns": [{"kind": "key", "key": "a"}]},
            "label_review": {
                "status": "confirmed",
                "reviewed_at": "2026-11-07T12:00:00Z",
                "evidence": [
                    {
                        "field": "trace.result",
                        "quote": "mechanical evidence quote",
                        "phase": "post_call",
                    }
                ],
                "note": "reviewed",
            },
            "tags": ["movement"],
        }
    )


def test_node_case_requires_every_envelope_field() -> None:
    with pytest.raises(ValidationError):
        NodeCase.model_validate({})

    assert all(field.is_required() for field in NodeCase.model_fields.values())


def test_node_case_accepts_a_complete_confirmed_case_without_prompt_leaks() -> None:
    case = _case()

    case.assert_prompt_is_unleaked()

    assert case.label_review.status == "confirmed"
    assert isinstance(case.label, ChooseLabel)


@pytest.mark.parametrize(
    "prompt_text",
    [
        "Frozen prompt only; historical model output",
        "Frozen prompt only; mechanical evidence quote",
    ],
)
def test_node_case_rejects_baseline_output_and_post_call_evidence_leaks(prompt_text: str) -> None:
    case = _case(prompt_text)

    with pytest.raises(AssertionError):
        case.assert_prompt_is_unleaked()


def test_node_case_allows_evidence_that_was_in_the_prompt() -> None:
    case = _case()
    payload = case.model_dump(mode="json")
    payload["label_review"]["evidence"] = [
        {"field": "prompt.scene", "quote": "Frozen prompt only", "phase": "in_prompt"}
    ]

    NodeCase.model_validate(payload).assert_prompt_is_unleaked()
