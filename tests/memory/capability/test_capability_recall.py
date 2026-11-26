"""capability 的 recall：分族路由（act/task/episode 摘要/knowledge）与截断、limit 前置。

只经 `MemoryCapability.recall` 公开口；各族顺序（act step 升序 → task total_acts 升序、
episode 摘要自然序）是读口自己的约定，调用方不传排序参数。
"""

from __future__ import annotations

import pytest

from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.schemas.memory import KnowledgeRecord
from tests._doubles.knowledge import seed_knowledge
from tests._doubles.meilisearch_server import fake_knowledge_store

_RUN = "r1"
_EP = "e1"


def _capability(tmp_path) -> MemoryCapability:
    return MemoryCapability(knowledge_store=fake_knowledge_store(tmp_path))


def _seed_knowledge(root, payload: dict[str, str]) -> None:
    seed_knowledge(
        root,
        KnowledgeRecord.model_validate(payload),
    )












def test_recall_with_query_returns_knowledge_with_backend_score(tmp_path) -> None:
    """静态知识召回保留后端分数与本地来源。"""

    # Arrange
    capability = _capability(tmp_path)
    _seed_knowledge(
        tmp_path,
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
            tmp_path,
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




def test_recall_with_knowledge_query_and_zero_limit_raises_assertion(tmp_path) -> None:
    """召回入口拒绝静态知识查询的零上限。"""

    # Arrange
    capability = _capability(tmp_path)
    _seed_knowledge(
        tmp_path,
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
