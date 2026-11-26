"""capability 的 recall：分族路由（act/task/episode 摘要/knowledge）与截断、limit 前置。

只经 `MemoryCapability.recall` 公开口；各族顺序（act step 升序 → task total_acts 升序、
episode 摘要自然序）是读口自己的约定，调用方不传排序参数。
"""

from __future__ import annotations

import pytest
from _doubles.memory import DeterministicEmbedder, OverlapReranker

from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.schemas.memory import ActMemory, EpisodeMemory, KnowledgeRecord, TaskMemory
from tests._doubles.knowledge import seed_knowledge
from tests._doubles.meilisearch_server import fake_knowledge_store

_RUN = "r1"
_EP = "e1"


def _capability(tmp_path) -> MemoryCapability:
    return MemoryCapability(
        DeterministicEmbedder(),
        OverlapReranker(),
        memory_root=tmp_path,
        knowledge_store=fake_knowledge_store(tmp_path),
        fuse_multiplier=3,
        fuse_floor=10,
    )


def _seed_knowledge(capability: MemoryCapability, payload: dict[str, str]) -> None:
    seed_knowledge(
        capability.root,
        KnowledgeRecord.model_validate(payload),
    )


def _act(step: int = 1, episode_id: str = _EP) -> dict:
    place = ActMemory.Observation.Place(map_id=12, x=13, y=8)
    obs = ActMemory.Observation(facts={"overlay": "none"}, step=step, place=place, scene="")
    return ActMemory(
        before=obs,
        action="up",
        after=obs,
        step=step,
        episode_id=episode_id,
        run_id=_RUN,
        task_id="t1",
        observations=[],
        outcome=None,
        task_goal_id="",
        before_frame=None,
        after_frame=None,
    ).model_dump()


def _task(task_id: str = "t1", episode_id: str = _EP, total_acts: int = 1) -> dict:
    return TaskMemory(
        run_id=_RUN,
        episode_id=episode_id,
        task_id=task_id,
        goal="走到草丛",
        termination="goal_done",
        reason="到达",
        steps_used=3,
        total_acts=total_acts,
        summary=f"task {task_id} 的总结。",
        quality_score=0.5,
        quality_rationale="常规移动。",
        facts=[],
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        task_goal_id="",
        summary_source="llm",
    ).model_dump()


def _episode(episode_id: str, markdown: str = "", summary: str = "") -> dict:
    return EpisodeMemory(
        episode_id=episode_id,
        run_id=_RUN,
        goal="g",
        steps=1,
        summary=summary,
        quality_score=0.0,
        quality_rationale="-",
        markdown=markdown,
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        run_goal="",
        episode_goal_id="",
        acts_used=0,
        termination="",
        reason="",
        summary_source="llm",
    ).model_dump()


def test_recall_by_episode_id_returns_acts_in_step_order_then_tasks(tmp_path) -> None:
    """同局 recall：先 act（step 升序），后 task（total_acts 升序）——与写入顺序无关。

    task 族没有 append 单调约束，仍乱序写（t2 先于 t1、total_acts 5 先于 2），读回的
    total_acts 升序与写入序相反，排序验证保留；act/object 按 O6 修复后的契约升序写。
    """

    # Arrange
    capability = _capability(tmp_path)
    capability.memorize(
        [
            {"kind": "task", "payload": _task("t2", total_acts=5)},
            {"kind": "act", "payload": _act(step=1)},
            {"kind": "task", "payload": _task("t1", total_acts=2)},
            {"kind": "act", "payload": _act(step=2)},
        ]
    )

    # Act
    ids = [row["id"] for row in capability.index({"episode_id": _EP})]
    ids.extend(row["id"] for row in capability.index({"task_id": "t1"}))
    expanded, missing = capability.expand(ids)
    items = sorted(
        expanded,
        key=lambda item: (
            {"act": 0, "task": 1}.get(item["kind"], 2),
            item["payload"].get("step", item["payload"].get("total_acts", 0)),
        ),
    )

    # Assert
    kinds = [item["kind"] for item in items]
    assert kinds == ["act", "act", "task", "task"]
    assert [item["payload"]["step"] for item in items[:2]] == [1, 2]
    assert [item["payload"]["total_acts"] for item in items[2:]] == [2, 5]
    assert missing == []


def test_recall_by_run_id_returns_episode_summaries_in_natural_order(tmp_path) -> None:
    """run_id → episode 摘要按 episode_id 自然序（r1-ep2 排在 r1-ep10 之前）。"""

    # Arrange
    capability = _capability(tmp_path)
    capability.memorize(
        [
            {
                "kind": "episode",
                "payload": _episode(f"r1-ep{n}", markdown=f"第 {n} 局。", summary=f"第 {n} 局。"),
            }
            for n in (10, 2, 12, 1, 11, 3)
        ]
    )

    # Act
    ids = [row["id"] for row in capability.index({"run_id": _RUN})]
    items, missing = capability.expand(ids)

    # Assert
    assert [item["payload"]["episode_id"] for item in items] == [
        "r1-ep1",
        "r1-ep2",
        "r1-ep3",
        "r1-ep10",
        "r1-ep11",
        "r1-ep12",
    ]
    assert missing == []


def test_recall_with_query_returns_knowledge_with_backend_score(tmp_path) -> None:
    """静态知识召回保留后端分数与本地来源。"""

    # Arrange
    capability = _capability(tmp_path)
    _seed_knowledge(
        capability,
        {
            "topic": "grass",
            "text": "草丛里会遇到野生宝可梦。",
            "source": f"{_RUN}/{_EP}",
            "run_id": _RUN,
            "episode_id": _EP,
        },
    )

    # Act
    items = [item for item in capability.recall("草丛") if item["kind"] == "knowledge"]

    # Assert
    assert items, "应命中刚写入的知识"
    assert items[0]["score"] == 1.0
    assert items[0]["payload"]["source"] == f"{_RUN}/{_EP}"
    expanded, missing = capability.expand([items[0]["uuid"]])
    assert expanded == [{**items[0], "score": None}]
    assert missing == []


def test_recall_rejects_an_empty_knowledge_query(tmp_path) -> None:
    """D12：Recall 只执行 knowledge 语义检索，空 query 由入口拒绝。"""
    capability = _capability(tmp_path)
    with pytest.raises(AssertionError, match="non-empty query"):
        capability.recall("")


def test_recall_truncates_to_limit(tmp_path) -> None:
    """静态知识的结果数最多为 limit。"""

    # Arrange
    capability = _capability(tmp_path)
    for step in range(1, 4):
        _seed_knowledge(
            capability,
            {
                "topic": f"topic_{step}",
                "text": "草丛知识",
                "source": str(step),
                "run_id": _RUN,
                "episode_id": _EP,
            },
        )

    # Act
    items = capability.recall("草丛", limit=2)

    # Assert
    assert len(items) == 2


def test_recall_with_episode_query_and_zero_limit_raises_assertion(tmp_path) -> None:
    """D5：episode 分支 + query + limit=0 → AssertionError（rank 的 fuse_top_k 前置）。"""

    # Arrange
    capability = _capability(tmp_path)
    capability.memorize(
        [{"kind": "episode", "payload": _episode("r1-ep1", markdown="一。", summary="一。")}]
    )

    # Act / Assert
    with pytest.raises(AssertionError):
        capability.recall("草丛", limit=0)


def test_recall_with_knowledge_query_and_zero_limit_raises_assertion(tmp_path) -> None:
    """召回入口拒绝静态知识查询的零上限。"""

    # Arrange
    capability = _capability(tmp_path)
    _seed_knowledge(
        capability,
        {
            "topic": "grass",
            "text": "草丛里会遇到野生宝可梦。",
            "source": f"{_RUN}/{_EP}",
            "run_id": _RUN,
            "episode_id": _EP,
        },
    )

    # Act / Assert
    with pytest.raises(AssertionError):
        capability.recall("草丛", limit=0)
