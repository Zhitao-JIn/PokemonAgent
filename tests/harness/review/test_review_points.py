"""judge 裁决直接成为最终结果，并继续为下一轮规划提供模型反馈。"""

from __future__ import annotations

import json
from pathlib import Path

from _fake_run import every, never, run_fake

from pokemon_agent.schemas.harness import FromHarnessToBrainToolChooseOnceReq
from pokemon_agent.schemas.harness.domain import JudgeFeedback


def _content(event: dict[str, object]) -> dict[str, object]:
    return json.loads(str(event["content"]))


def test_judge_verdict_is_final_and_has_no_review_fields(tmp_path: Path) -> None:
    events = run_fake(tmp_path, episode=every(2), run=every(1))

    verdicts = [_content(event) for event in events if event["kind"] == "judge_verdict"]
    settlements = [
        _content(event) for event in events if event["kind"] in {"settle_goal", "settle_task"}
    ]

    assert verdicts and settlements
    assert all(not {"audit", "human_note"} & set(content) for content in verdicts)
    assert all("audit" not in content for content in settlements)
    assert not any(event["kind"] == "review_audit" for event in events)


def test_continue_judgement_reaches_the_next_decomposition(tmp_path: Path) -> None:
    events = run_fake(tmp_path, episode=never, run=every(1))

    decompose_prompts = [
        str(_content(event)["prompt"]) for event in events if event["kind"] == "decompose_call"
    ]

    assert len(decompose_prompts) > 1
    assert "判定员说：continue——w" in decompose_prompts[1]


def test_task_choose_and_judge_feedback_have_no_human_audit_slot() -> None:
    assert "human_note" not in FromHarnessToBrainToolChooseOnceReq.model_fields
    assert set(JudgeFeedback.model_fields) == {"decision", "why"}
