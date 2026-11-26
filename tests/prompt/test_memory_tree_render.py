"""v2 扁平笔记的渲染约束。"""

from __future__ import annotations

import pytest
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY


from pokemon_agent.prompt import BackgroundNoteRecord, PromptGateway


def _body(kind: str, identifier: str, **overrides: object) -> dict[str, object]:
    common: dict[str, object] = {
        "goal": f"{identifier} 目标",
        "termination": "goal_done",
        "summary": "",
        "quality_score": 0.5,
        "quality_rationale": "不进入树正文",
        "tags": ["不进入树正文"],
        "markdown": "不进入树正文",
    }
    if kind == "task":
        common.update(
            run_id="run-a",
            episode_id="episode-a",
            task_id=identifier,
            steps_used=2,
            total_acts=2,
        )
    elif kind == "episode":
        common.update(
            run_id="run-a",
            episode_id=identifier,
            steps=3,
            acts_used=4,
        )
    else:
        common.update(run_id=identifier, run_goal=f"{identifier} 总目标", episodes=2, succeeded=1)
    common.update(overrides)
    return common


def test_memory_tree_v2_keeps_flat_note_order_and_renders_scoped_memory(
) -> None:
    topic = BackgroundNoteRecord(
        id="topic", scope=None, title="topic", text="# Topic\nVerbatim body", memory=None
    )
    task = BackgroundNoteRecord.model_validate(
        dict(
            id="task",
            scope="campaign/default/run/r/episode/e/task/t",
            title="Task note",
            text="Raw unit text",
            memory=_body("task", "t", summary="机械摘要"),
        )
    )

    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)
    fragment = gateway._units["memory_tree"]
    rendered = gateway._compose("memory_tree", fragment.params_type(nodes=[topic, task]))

    assert rendered.startswith(topic.text + "\n\n### Task note")
    assert task.scope in rendered and "机械摘要" in rendered
    assert task.text not in rendered
