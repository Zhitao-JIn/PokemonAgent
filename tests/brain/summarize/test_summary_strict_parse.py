"""Strict summary parsing, explicit failure reasons, and ignored-field warnings."""

from __future__ import annotations

import json

import pytest
from _doubles.llm import ScriptedJudge, text_reply

from pokemon_agent.brain import Brain
from pokemon_agent.brain.errors import SummarizeAttemptFailed


def summary_payload() -> dict[str, object]:
    return {
        "summary": "reached the gym",
        "reason": "the route was clear",
        "quality_rationale": "specific and reusable",
        "markdown": "# Route",
        "reusable_patterns": ["follow the north path"],
        "critical_decisions": ["skip the shop"],
        "failure_points": ["avoid the grass"],
        "applicable_scenes": ["route"],
        "tags": ["navigation"],
        "quality_score": 0.8,
        "index": {"headline": "Gym route", "keys": [], "evidence": []},
    }


def summarize_output(output: str):
    brain = Brain(summary_llm=ScriptedJudge(text_reply(output)))
    return brain.summarize(
        prompt="summarize",
        goal="reach the gym",
        history=["walk north"],
        success=True,
        steps=1,
        max_steps=3,
        grounding_texts=[],
        termination="goal_done",
    )


def test_a_complete_summary_object_is_accepted() -> None:
    result = summarize_output(json.dumps(summary_payload()))

    assert result.summary.summary == "reached the gym"
    assert result.calls[0].error_kind == ""


@pytest.mark.parametrize(
    ("output", "reason"),
    [
        (
            json.dumps({key: value for key, value in summary_payload().items() if key != "reason"}),
            "缺少字段：reason",
        ),
        (
            json.dumps({**summary_payload(), "tags": "navigation"}),
            "字段类型错误：tags 应为 字符串数组",
        ),
        (json.dumps({"summary": summary_payload()}), "缺少字段：reason"),
        ("not JSON", "不是合法 JSON："),
    ],
    ids=["missing-field", "wrong-type", "outer-wrapper", "non-json"],
)
def test_invalid_summary_shapes_fail_with_a_specific_reason(output: str, reason: str) -> None:
    with pytest.raises(SummarizeAttemptFailed) as caught:
        summarize_output(output)

    assert caught.value.call.error_kind == "ParseFailure"
    assert reason in caught.value.call.error


def test_protocol_extra_fields_are_ignored_and_reported_in_sorted_order() -> None:
    output = json.dumps({**summary_payload(), "zeta": "ignored", "filename": "old-name"})

    result = summarize_output(output)

    assert result.summary.summary == "reached the gym"
    assert result.calls[0].payload["warn_summary_extra_fields"] == "filename,zeta"


def test_protocol_extra_fields_are_reported_when_strict_parsing_fails() -> None:
    output = json.dumps({**summary_payload(), "tags": "navigation", "filename": "ignored"})

    with pytest.raises(SummarizeAttemptFailed) as caught:
        summarize_output(output)

    assert caught.value.call.error_kind == "ParseFailure"
    assert caught.value.call.payload["warn_summary_extra_fields"] == "filename"
