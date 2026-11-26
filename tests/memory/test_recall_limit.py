"""召回上限由调用方决定；MCP 的默认上限保持为 8。"""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from _doubles.memory_server import Embedder, Reranker, act, memory_server_context
from mcp.shared.memory import create_connected_server_and_client_session

from pokemon_agent.mcp_servers import memory_server
from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.schemas.harness import FromHarnessToMemoryToolRecallReq
from pokemon_agent.schemas.memory import EpisodeMemory, KnowledgeRecord, RunMemory
from tests._doubles.knowledge import seed_knowledge
from tests._doubles.meilisearch_server import fake_knowledge_store


@pytest.fixture
def capability(tmp_path: Path) -> MemoryCapability:
    """两条 act、十条 episode 与十条可召回的静态知识。"""
    memory = MemoryCapability(
        Embedder(),
        Reranker(),
        tmp_path,
        knowledge_store=fake_knowledge_store(tmp_path),
        fuse_multiplier=3,
        fuse_floor=10,
    )
    records = [act(1), act(2)]
    for index in range(10):
        episode = EpisodeMemory(
            run_id=f"run{index}",
            episode_id="episode",
            goal="field",
            steps=1,
            summary="field",
            markdown="field",
            quality_score=0.5,
            quality_rationale="example",
            pointers=[],
            index={"headline": "", "keys": [], "evidence": []},
            run_goal="",
            episode_goal_id="",
            acts_used=0,
            termination="",
            reason="",
            summary_source="llm",
        )
        memory._store("episode").put(
            metadata={
                "run_id": episode.run_id,
                "episode_id": episode.episode_id,
                "run_goal": episode.run_goal,
                "episode_goal_id": episode.episode_goal_id,
                "success": str(episode.success),
                "quality_score": f"{episode.quality_score:.2f}",
                "scene": "|".join(episode.applicable_scenes),
            },
            payload=episode.model_dump(exclude={"markdown"}),
            text=episode.markdown,
        )
        seed_knowledge(
            tmp_path,
            KnowledgeRecord(
                topic=f"topic_{index}",
                text="field",
                source="example",
                run_id="run",
                episode_id="episode",
            ),
        )
    memory.memorize(records)
    return memory


@pytest.mark.parametrize("explicit_none", [False, True])
def test_unlimited_recall_keeps_every_knowledge_item(
    capability: MemoryCapability, explicit_none: bool
) -> None:
    arguments: dict[str, Any] = {"limit": None} if explicit_none else {}

    items = capability.recall("field", **arguments)

    assert len(items) == 10
    assert [item["kind"] for item in items] == ["knowledge"] * 10


def test_integer_limit_preserves_knowledge_ranking(
    capability: MemoryCapability,
) -> None:
    all_items = capability.recall("field", limit=None)

    items = capability.recall("field", limit=3)

    assert items == all_items[:3]
    assert [item["kind"] for item in items] == ["knowledge"] * 3


@pytest.mark.parametrize("limit, expected", [(None, 10), (3, 3)])
def test_index_and_expand_run_read_respects_caller_selected_count(
    tmp_path: Path, limit: int | None, expected: int
) -> None:
    capability = MemoryCapability(
        Embedder(),
        Reranker(),
        tmp_path,
        knowledge_store=fake_knowledge_store(tmp_path),
        fuse_multiplier=3,
        fuse_floor=10,
    )
    records = [
        {
            "kind": "run",
            "payload": RunMemory(
                run_id=f"r{index}",
                run_goal="field",
                episodes=0,
                succeeded=0,
                summary="",
                quality_score=0.5,
                quality_rationale="example",
                pointers=[],
                index={"headline": "", "keys": [], "evidence": []},
                campaign_id="default",
                acts_used=0,
                termination="",
                reason="",
                summary_source="llm",
            ).model_dump(),
        }
        for index in range(10)
    ]
    capability.memorize(records)

    rows = capability.index({"campaign_id": "default"})
    ids = [row["id"] for row in rows][:expected]
    items, missing = capability.expand(ids)

    assert len(items) == expected
    assert [item["payload"]["run_id"] for item in items] == [f"r{i}" for i in range(expected)]
    assert missing == []


def test_recall_request_keeps_default_and_accepts_none() -> None:
    assert FromHarnessToMemoryToolRecallReq(query="field").limit == 8
    assert FromHarnessToMemoryToolRecallReq(query="field", limit=None).limit is None
    with pytest.raises(ValueError):
        FromHarnessToMemoryToolRecallReq(query="field", limit=0)


def test_mcp_requires_limit_and_null_keeps_all(tmp_path: Path) -> None:
    with memory_server_context(tmp_path / "server") as (capability, tool):
        for step in range(10):
            seed_knowledge(
                capability.root,
                KnowledgeRecord(
                    topic=f"topic_{step}",
                    text="field",
                    source=str(step),
                    run_id="r1",
                    episode_id="episode",
                ),
            )

        default = tool.recall(FromHarnessToMemoryToolRecallReq(query="field"))
        unlimited = tool.recall(FromHarnessToMemoryToolRecallReq(query="field", limit=None))
        missing_limit, direct_default, direct_null = asyncio.run(_server_limits())

        assert missing_limit
        assert len(default.items) == len(direct_default) == 8
        assert len(unlimited.items) == len(direct_null) == 10


async def _server_limits() -> tuple[bool, list[dict[str, Any]], list[dict[str, Any]]]:
    """通过 MCP 检查缺少 limit、显式上限和 null 三种调用。"""
    async with create_connected_server_and_client_session(memory_server.mcp._mcp_server) as session:
        await session.initialize()
        missing = await session.call_tool("recall", {"query": "field"})
        results: list[list[dict[str, Any]]] = []
        for arguments in ({"limit": 8}, {"limit": None}):
            response = await session.call_tool("recall", {"query": "field", **arguments})
            assert not response.isError
            results.append(json.loads(response.content[0].text)["data"]["items"])
        return missing.isError, results[0], results[1]
