"""Demonstrate legacy-label mapping with inline source fixtures."""

from __future__ import annotations

import pytest

from evals.choose_node.dataset.build.migrate import map_legacy_choose_case
from evals.common.node_case import EvidenceQuote, ExactValue, KeyPattern, OneOfValues, ScriptPattern
from evals.judge_node.dataset.build.migrate import map_legacy_judge_case


def _source() -> dict[str, object]:
    return {
        "run_id": "eval-mid_sample#t2",
        "task_id": "task-1",
        "trace_uuid": "uuid-1",
        "trace_seq": 15,
        "trace_file": "trace/uuid-1.json",
        "prompt_task": "decide_action",
        "prompt_version": "v19",
        "prompt_hash": "hash-1",
    }


@pytest.mark.parametrize(
    ("expected", "rule", "pattern_types"),
    [
        (
            {
                "kind": "avoid_actions",
                "forbidden": [{"script": "walk_to", "args": {"x": 2, "y": [4, 5]}}],
            },
            "forbid",
            (ScriptPattern, ExactValue, OneOfValues),
        ),
        (
            {"kind": "script_in", "scripts": ["exit_map", "talk_to_adjacent_npc"]},
            "allow_only",
            (ScriptPattern,),
        ),
        ({"kind": "not_bare_key", "key": "a"}, "forbid", (KeyPattern,)),
    ],
)
def test_legacy_choose_labels_map_to_closed_patterns(
    expected: dict[str, object], rule: str, pattern_types: tuple[type, ...]
) -> None:
    candidate = map_legacy_choose_case(
        {
            "case_id": "inline-case",
            "source": _source(),
            "prompt": "The frozen prompt excludes this exact evidence phrase.",
            "baseline_output": '{"action":"walk_to"}',
            "expected": expected,
            "images": [],
            "keys": ["up", "a"],
        },
        [EvidenceQuote(field="legacy.evidence", quote="exact source phrase", phase="post_call")],
        "legacy_inline",
    )

    assert candidate.case.label.rule == rule
    assert all(isinstance(pattern, pattern_types[0]) for pattern in candidate.case.label.patterns)
    assert candidate.case.label_review.status == "pending"
    assert candidate.case.prompt_origin == "legacy"
    assert candidate.case.source.sample_id == "mid_sample"
    assert candidate.case.source.time_index == 2


def test_legacy_judge_label_maps_with_pending_evidence() -> None:
    candidate = map_legacy_judge_case(
        {
            "case_id": "inline-judge",
            "source": {**_source(), "mechanical_outcome": "fail"},
            "prompt": "The goal requires a completed task.",
            "baseline_raw": '{"decision":"achieved"}',
            "baseline_decision": "achieved",
            "expected_decision": "continue",
            "goal": {"goal": "Reach the destination.", "success_criteria": "Be outside the shop."},
            "images": [],
        },
        "run",
        [
            EvidenceQuote(
                field="legacy.source", quote='"mechanical_outcome": "fail"', phase="post_call"
            )
        ],
    )

    assert candidate.case.label.expected_decision == "continue"
    assert candidate.case.label.error_type == "false_achieved"
    assert candidate.case.label_review.status == "pending"
    assert candidate.case.label_review.evidence[0].field == "legacy.source"
