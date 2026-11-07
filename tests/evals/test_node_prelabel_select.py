"""Show how selection reserves rule slots and fills correct-control strata."""

from __future__ import annotations

from typing import Literal

from evals.common.node_case import (
    CaseSource,
    ChooseLabel,
    FrozenPrompt,
    JudgeLabel,
    KeyPattern,
    LabelReview,
    NodeCase,
    NodeLabel,
)
from evals.common.node_prelabel_models import Candidate
from evals.common.node_prelabel_quota import select_candidates


def _candidate(
    node: Literal["choose", "judge"],
    layer: Literal["task", "episode", "run"],
    rule: str,
    sample: str,
    step: int,
    label: NodeLabel,
) -> Candidate:
    case = NodeCase(
        case_id=f"{sample}_{node}_{rule}_{step}",
        node=node,
        tier="short",
        layer=layer,
        source=CaseSource(
            baseline="synthetic",
            sample_id=sample,
            time_index=1,
            run_id="run-1",
            task_id="task-1",
            trace_uuid=f"uuid-{sample}-{rule}-{step}",
            trace_seq=step,
            trace_file="synthetic.json",
        ),
        prompt=FrozenPrompt(task="t", version="v", hash="h", text="prompt"),
        prompt_origin="baseline_871",
        images=[],
        scene="walk",
        keys=["a"],
        baseline_output="",
        label=label,
        label_review=LabelReview(status="pending", reviewed_at="", evidence=[], note=""),
        tags=[node, "short", f"rule_{rule}"],
    )
    return Candidate(case=case, rule_id=rule, proposed=label, needs_human_check=False, notes=[])


def _choose(rule: str, sample: str, step: int) -> Candidate:
    label = ChooseLabel(rule="forbid", patterns=[KeyPattern(kind="key", key="a")])
    return _candidate("choose", "task", rule, sample, step, label)


def _judge(
    rule: str, layer: Literal["task", "episode", "run"], sample: str, step: int
) -> Candidate:
    error = "correct" if rule == "H5" else "false_achieved"
    label = JudgeLabel(expected_decision="continue", error_type=error, basis="synthetic")
    return _candidate("judge", layer, rule, sample, step, label)


def test_choose_reserves_rule_slots_ahead_of_c0() -> None:
    pool = [
        _choose("C0", "sample-a", 1),
        _choose("C0", "sample-a", 2),
        _choose("C2", "sample-a", 3),
    ]

    selected = select_candidates(pool, "choose", 2)

    assert sorted(item.rule_id for item in selected) == ["C0", "C2"]


def test_choose_keeps_rule_hits_when_c0_could_fill_the_sample() -> None:
    pool = [
        _choose("C0", "sample-a", 1),
        _choose("C0", "sample-a", 2),
        _choose("C1", "sample-a", 3),
        _choose("C2", "sample-a", 4),
    ]

    selected = select_candidates(pool, "choose", 2)

    assert sorted(item.rule_id for item in selected) == ["C1", "C2"]


def test_judge_takes_one_control_per_layer_once_a_non_correct_exists() -> None:
    carried = [
        _judge("H4", "episode", "sample-e", 1),
        _judge("H3", "task", "sample-t", 1),
        _judge("H1", "run", "sample-r", 1),
    ]
    pool = [
        _judge("H5", "task", "sample-t", 2),
        _judge("H5", "episode", "sample-e", 2),
        _judge("H5", "run", "sample-r", 2),
    ]

    selected = select_candidates(pool, "judge", 6, carried=carried)

    carried_ids = {item.case.case_id for item in carried}
    added = [item for item in selected if item.case.case_id not in carried_ids]
    assert sorted(item.case.layer for item in added) == ["episode", "run", "task"]
    assert {item.rule_id for item in added} == {"H5"}


def test_judge_never_exceeds_half_controls_per_layer() -> None:
    carried = [_judge("H3", "task", "sample-t", 1)]
    pool = [_judge("H5", "task", "sample-t", 2), _judge("H5", "task", "sample-t2", 3)]

    selected = select_candidates(pool, "judge", 3, carried=carried)

    controls = [item for item in selected if item.rule_id == "H5"]
    assert len(controls) == 1
