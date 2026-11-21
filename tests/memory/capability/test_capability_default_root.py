"""capability 的显式根：四族共用一个记忆根（原 test_memory_store.py 104/119/238）。

原文件随 CP7 删除；这三条加 root 属性一条是能力层契约（经 `MemoryCapability` 公开
方法，D1），store 层直调用例在 `tests/memory/store/`（CP6）。
"""

from __future__ import annotations

from _doubles.memory import DeterministicEmbedder, OverlapReranker

from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.schemas.memory import ActMemory, EpisodeMemory, RunMemory, TaskMemory
from tests._doubles.meilisearch_server import fake_knowledge_store

_RUN = "r1"
_EP = "e1"
_KINDS = ("step_memory", "task_memory", "episode_memory", "run_memory")


def _capability(tmp_path) -> MemoryCapability:
    return MemoryCapability(
        DeterministicEmbedder(),
        OverlapReranker(),
        memory_root=tmp_path,
        knowledge_store=fake_knowledge_store(tmp_path),
        fuse_multiplier=3,
        fuse_floor=10,
    )


def _act(step: int = 1) -> dict:
    obs = ActMemory.Observation(facts={"overlay": "none"}, step=step, scene="")
    return ActMemory(
        before=obs,
        action="up",
        after=obs,
        step=step,
        episode_id=_EP,
        run_id=_RUN,
        observations=[],
        outcome=None,
        task_id="",
        task_goal_id="",
        before_frame=None,
        after_frame=None,
    ).model_dump()


def _task() -> dict:
    return TaskMemory(
        run_id=_RUN,
        episode_id=_EP,
        task_id="t1",
        goal="走到草丛",
        termination="goal_done",
        reason="到达",
        steps_used=3,
        total_acts=1,
        summary="沿空地向北走到草丛边。",
        quality_score=0.5,
        quality_rationale="常规移动。",
        facts=[],
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        task_goal_id="",
        summary_source="llm",
    ).model_dump()


def _episode(episode_id: str) -> dict:
    return EpisodeMemory(
        episode_id=episode_id,
        run_id=_RUN,
        goal="g",
        steps=1,
        summary="一。",
        quality_score=0.0,
        quality_rationale="-",
        markdown="一。",
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        run_goal="",
        episode_goal_id="",
        acts_used=0,
        termination="",
        reason="",
        summary_source="llm",
    ).model_dump()


def _knowledge(text: str = "草丛里会遇到野生宝可梦。") -> dict:
    return {
        "topic": "草丛",
        "text": text,
        "source": f"{_RUN}/{_EP}",
        "run_id": _RUN,
        "episode_id": _EP,
    }


def _run(summary: str) -> dict:
    return RunMemory(
        run_id=_RUN,
        run_goal="走到草丛",
        episodes=1,
        succeeded=1,
        summary=summary,
        quality_score=0.5,
        quality_rationale="常规。",
        markdown=summary,
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        campaign_id="default",
        acts_used=0,
        termination="",
        reason="",
        summary_source="llm",
    ).model_dump()


def test_root_property_reports_explicit_memory_root(tmp_path) -> None:
    """root 属性如实报告调用方指定的记忆根。"""
    capability = MemoryCapability(
        DeterministicEmbedder(),
        OverlapReranker(),
        tmp_path / "memory",
        knowledge_store=fake_knowledge_store(tmp_path / "memory"),
        fuse_multiplier=3,
        fuse_floor=10,
    )

    # Assert
    assert capability.root == tmp_path / "memory"


def test_tool_puts_each_family_under_the_shared_root(tmp_path) -> None:
    """四族共用一个记忆根，各占其下 `<kind>/`——只有一个开关管四族（原 104）。"""

    # Act
    MemoryCapability(
        DeterministicEmbedder(),
        OverlapReranker(),
        tmp_path / "memory",
        knowledge_store=fake_knowledge_store(tmp_path / "memory"),
        fuse_multiplier=3,
        fuse_floor=10,
    )

    # Assert
    for kind in _KINDS:
        assert (tmp_path / "memory" / kind).is_dir(), kind


def test_explicit_memory_root_contains_each_family(tmp_path) -> None:
    """显式给 `memory_root` 时，四个动态记忆目录由 capability 创建。"""

    # Act
    MemoryCapability(
        DeterministicEmbedder(),
        OverlapReranker(),
        memory_root=tmp_path,
        knowledge_store=fake_knowledge_store(tmp_path),
        fuse_multiplier=3,
        fuse_floor=10,
    )

    # Assert
    for kind in _KINDS:
        assert (tmp_path / kind).is_dir(), kind
    assert not (tmp_path / "knowledge_memory").exists()
