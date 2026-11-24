"""三层对象的夹具与合成样本经 v3 笔记文本往返。"""

from __future__ import annotations

from typing import Any

import pytest
from _harness_fixtures.harness import GOAL, build_fake

from pokemon_agent.mcpclient.memlab_notes import (
    UnitMemory,
    compose_note,
    parse_unit_note,
    render_unit_note,
    unit_scope,
)
from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory, TaskMemory
from pokemon_agent.schemas.memory.datastore.task_memory import MemoryIndex

TRICKY = "第一行\n# 像标题的行\n\\反斜杠开头\n## 标签\n## 目标\n结尾换行\n"
CAMPAIGN = "default"


@pytest.fixture(scope="module")
def fixture_run(tmp_path_factory: pytest.TempPathFactory) -> Any:
    fake = build_fake(tmp_path_factory.mktemp("fake_run"), run_id="r1")
    fake.harness.run("r1", [GOAL])
    return fake.memory


def _index(headline: str = "") -> MemoryIndex:
    return MemoryIndex(
        headline=headline,
        keys=["k1", "多\n行键"],
        **{
            field: ["0-3"]
            for field in MemoryIndex.model_fields
            if field not in {"headline", "keys"}
        },
    )


def _body(variant: str) -> dict[str, Any]:
    if variant == "empty":
        return {"reason": "", "summary": "", "quality_score": 0.0, "quality_rationale": "",
                "index": MemoryIndex(), "markdown": ""}  # fmt: skip
    text = TRICKY if variant == "tricky" else "一句话总结"
    return {
        "reason": text,
        "summary": text,
        "reusable_patterns": ["先存档", "条目\n带换行", "\\n 字面量"],
        "critical_decisions": ["# 井号开头"],
        "failure_points": [""],
        "quality_score": 0.1 + 0.2,
        "quality_rationale": text,
        "tags": ["导航", "战斗"],
        "index": _index("标题" if variant == "plain" else ""),
        "markdown": f"# 正文\n\n## 目标\n{text}\n## 正文\n尾",
    }


def _task(variant: str, task_id: str = "t9") -> TaskMemory:
    return TaskMemory.model_validate(
        {
            "run_id": "r9",
            "episode_id": "r9-ep1",
            "task_goal_id": "tg\\1",
            "task_id": task_id,
            "goal": "到达\n商店",
            "termination": "stalled",
            "summary_source": "llm",
            "steps_used": 3,
            "total_acts": 5,
            "facts": [],
            "pointers": ["p"],
            "first_frame": "data:image/png;base64,AA",
            **_body(variant),
        }  # fmt: skip
    )


def _episode(variant: str) -> EpisodeMemory:
    return EpisodeMemory.model_validate(
        {
            "episode_id": "r9-ep1",
            "run_id": "r9",
            "run_goal": "通关",
            "episode_goal_id": "eg1",
            "goal": "买药",
            "steps": 2,
            "acts_used": 9,
            "termination": "goal_done",
            "summary_source": "mechanical",
            "applicable_scenes": ["shop", ""],
            "pointers": [],
            **_body(variant),
        }  # fmt: skip
    )


def _run(variant: str, campaign: str = CAMPAIGN) -> RunMemory:
    return RunMemory.model_validate(
        {
            "run_id": "r9",
            "campaign_id": campaign,
            "run_goal": "通关\r\n全程",
            "episodes": 3,
            "succeeded": 1,
            "acts_used": 40,
            "termination": "budget_exhausted",
            "summary_source": "fallback_empty",
            "applicable_scenes": [],
            "pointers": ["x"],
            **_body(variant),
        }  # fmt: skip
    )


def _stripped(memory: UnitMemory) -> UnitMemory:
    update: dict[str, Any] = {"pointers": []}
    if not isinstance(memory, RunMemory):
        update |= {"first_frame": None, "last_frame": None}
    return memory.model_copy(update=update)


def _round_trip(memory: UnitMemory, campaign: str = CAMPAIGN) -> UnitMemory:
    description, stamp, body = render_unit_note(memory)
    return parse_unit_note(compose_note(description, stamp, body), unit_scope(memory, campaign))


VARIANTS = ["plain", "tricky", "empty"]


def test_task_notes_round_trip_losslessly(fixture_run: Any) -> None:
    samples = [*fixture_run.tasks, *(_task(v) for v in VARIANTS)]

    assert len(samples) >= 5
    for memory in samples:
        assert _round_trip(memory) == _stripped(memory)


def test_episode_notes_round_trip_losslessly(fixture_run: Any) -> None:
    samples = [*fixture_run.episodes, *(_episode(v) for v in VARIANTS)]

    assert len(samples) >= 5
    for memory in samples:
        assert _round_trip(memory) == _stripped(memory)


def test_run_notes_round_trip_losslessly(fixture_run: Any) -> None:
    samples = [*fixture_run.runs, *(_run(v) for v in VARIANTS), _run("plain", "campaign-2")]

    assert len(samples) >= 5
    for memory in samples:
        assert _round_trip(memory, memory.campaign_id) == _stripped(memory)


def test_description_uses_headline_then_goal_then_first_sentence() -> None:
    memory = _task("plain")
    assert render_unit_note(memory)[0] == memory.index.headline
    memory = memory.model_copy(update={"index": MemoryIndex(), "goal": "取得徽章"})
    assert render_unit_note(memory)[0] == "取得徽章"
    memory = memory.model_copy(update={"goal": "", "summary": "获得徽章。走向出口。"})
    assert render_unit_note(memory)[0] == "获得徽章。"
