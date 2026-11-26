"""memory server 能力面（recall / memorize / index / expand）的 in-memory 端到端测试。

**钉住的事**（MCP 化定案 2026-09-29）：

1. 默认注册表暴露 `recall`、`memorize`、`index`、`run_exists`、`expand`；
2. `memorize` 按 kind 判别落四族（act / task / episode / run），拒绝写入 knowledge；
3. `recall` 分族规则：`conditions.episode_id` 圈本局（act step 升序 + task）、
   `conditions.run_id` 圈摘要、`query` 走 episode / knowledge 语义检索；
4. **双路径对齐**：经 MCP 调 server 与进程内直调 `MemoryCapability.recall`，
   同输入结果逐字段一致（一份实现两模式共用的验证）。

不连网、不碰模拟器、不调真模型（Fake embedder / reranker，全零向量）；
transport 用 SDK 的 in-memory 通道（`create_connected_server_and_client_session`）。
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

from mcp.shared.memory import create_connected_server_and_client_session

from pokemon_agent.mcp_servers import memory_server
from pokemon_agent.mcpclient.memory_local import MemoryTool
from pokemon_agent.mcpclient.memory_tool import MemoryMcpTool
from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolMemorizeReq,
    FromHarnessToMemoryToolRunExistsReq,
)
from pokemon_agent.schemas.memory import (
    ActMemory,
    EpisodeMemory,
    KnowledgeRecord,
    RunMemory,
    TaskMemory,
)
from tests._doubles.knowledge import seed_knowledge
from tests._doubles.meilisearch_server import fake_knowledge_store
from tests._doubles.memory_server import InMemoryClient


class _FakeEmbedder:
    """最小假件：全零向量（构造期不被调用）。"""

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] * 4 for _ in texts]


class _FakeReranker:
    """最小假件：全零分。"""

    def rerank(self, query: str, documents: list[str]) -> list[float]:
        return [0.0] * len(documents)


# ---- 记录构造（各 kind 的最小合法 payload） ----

RUN = "r1"
EP = "e1"


def _act_payload(step: int = 1) -> dict[str, Any]:
    obs = ActMemory.Observation(facts={"overlay": "none"}, step=step, scene="")
    return ActMemory(
        before=obs,
        action="up",
        after=obs,
        step=step,
        task_id="t1",
        task_goal_id="tg1",
        episode_id=EP,
        run_id=RUN,
        observations=[],
        outcome=None,
        before_frame=None,
        after_frame=None,
    ).model_dump()


def _task_payload(task_id: str = "t1") -> dict[str, Any]:
    return TaskMemory(
        run_id=RUN,
        episode_id=EP,
        task_id=task_id,
        goal="走到草丛",
        termination="goal_done",
        reason="到达",
        steps_used=3,
        total_acts=3,
        summary="沿空地向北走到草丛边。",
        quality_score=0.5,
        quality_rationale="常规移动。",
        facts=[],
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        task_goal_id="",
        summary_source="llm",
    ).model_dump()


def _episode_payload() -> dict[str, Any]:
    return EpisodeMemory(
        episode_id=EP,
        run_id=RUN,
        goal="走到草丛",
        termination="goal_done",
        steps=0,
        summary="这一局走到了草丛边。",
        markdown="这一局走到了草丛边。",
        quality_score=0.5,
        quality_rationale="常规。",
        applicable_scenes=["walk"],
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        run_goal="",
        episode_goal_id="",
        acts_used=0,
        reason="",
        summary_source="llm",
    ).model_dump()


def _knowledge_payload(
    topic: str = "草丛", text: str = "草丛里会遇到野生宝可梦。"
) -> dict[str, Any]:
    return {"topic": topic, "text": text, "source": f"{RUN}/{EP}", "run_id": RUN, "episode_id": EP}


# ---- harness：能力注入 + in-memory 通道 ----


def _build_capability(tmp_path: Any) -> MemoryCapability:
    cap = MemoryCapability(
        embedding_provider=_FakeEmbedder(),
        reranker_provider=_FakeReranker(),
        memory_root=tmp_path,
        knowledge_store=fake_knowledge_store(tmp_path),
        fuse_multiplier=3,
        fuse_floor=10,
    )
    memory_server.start(cap)
    return cap


async def _with_server(
    flow: Callable[[Any], Awaitable[Any]],
) -> Any:
    """在 SDK 的 in-memory 通道里跑一个 async 流程（session 已 initialize）。"""
    async with create_connected_server_and_client_session(memory_server.mcp._mcp_server) as session:
        await session.initialize()
        return await flow(session)


async def _call(session: Any, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    result = await session.call_tool(name, arguments)
    assert result.isError is False, f"{name} errored: {result.content}"
    return json.loads(result.content[0].text)


# ---- 测试 ----


def test_registry_exposes_exactly_five_memory_tools(tmp_path):
    """默认注册表暴露回忆、写入、目录、存在性探针与展开五项能力。"""
    _build_capability(tmp_path)

    async def flow(session: Any) -> list[str]:
        tools = await session.list_tools()
        return sorted(t.name for t in tools.tools)

    assert asyncio.run(_with_server(flow)) == [
        "expand",
        "index",
        "memorize",
        "recall",
        "run_exists",
    ]


def test_run_exists_round_trips_through_memory_tool_and_mcp(tmp_path):
    """MCP 传输在写入前返回 false，写入 run 记录后返回 true。"""
    capability = _build_capability(tmp_path)
    client = InMemoryClient("in-memory", request_timeout=300.0)

    try:
        client.start()
        tool = MemoryTool(MemoryMcpTool(client))
        before = tool.run_exists(FromHarnessToMemoryToolRunExistsReq(run_id=RUN))
        tool.memorize(
            FromHarnessToMemoryToolMemorizeReq(records=[{"kind": "act", "payload": _act_payload()}])
        )
        after = tool.run_exists(FromHarnessToMemoryToolRunExistsReq(run_id=RUN))
        alias = tool.run_exists(FromHarnessToMemoryToolRunExistsReq(run_id="alias"))

        assert before.exists is False
        assert after.exists is True
        assert alias.exists is False
        assert capability.run_exists(RUN) is True
    finally:
        client.stop()


def test_index_expand_envelopes_rejections_and_existing_records(tmp_path):
    capability = _build_capability(tmp_path)
    first = capability.memorize([{"kind": "act", "payload": _act_payload()}])[0]

    async def flow(session: Any) -> tuple[dict, dict, dict, dict, dict, dict]:
        rows = await _call(session, "index", {"scope": {"task_id": "t1"}})
        bad_scope = await _call(session, "index", {"scope": {"unknown": "x"}})
        expanded = await _call(session, "expand", {"ids": [first["uuid"], "missing"]})
        repeated = await _call(
            session,
            "memorize",
            {
                "records": [
                    {
                        "kind": "run",
                        "payload": {
                            "run_id": "r1",
                            "campaign_id": "camp",
                            "run_goal": "goal",
                            "episodes": 0,
                            "succeeded": 0,
                            "acts_used": 0,
                            "termination": "goal_done",
                            "reason": "test",
                            "summary_source": "llm",
                            "summary": "summary",
                            "markdown": "detail",
                            "quality_score": 0.5,
                            "quality_rationale": "test",
                            "pointers": [],
                            "index": {"headline": "", "keys": [], "evidence": []},
                        },
                    },
                    {
                        "kind": "run",
                        "payload": {
                            "run_id": "r1",
                            "campaign_id": "camp",
                            "run_goal": "goal",
                            "episodes": 0,
                            "succeeded": 0,
                            "acts_used": 0,
                            "termination": "goal_done",
                            "reason": "test",
                            "summary_source": "llm",
                            "summary": "summary",
                            "markdown": "detail",
                            "quality_score": 0.5,
                            "quality_rationale": "test",
                            "pointers": [],
                            "index": {"headline": "", "keys": [], "evidence": []},
                        },
                    },
                ]
            },
        )
        first_task = await _call(
            session, "memorize", {"records": [{"kind": "task", "payload": _task_payload()}]}
        )
        repeated_task = await _call(
            session, "memorize", {"records": [{"kind": "task", "payload": _task_payload()}]}
        )
        return rows, bad_scope, expanded, repeated, first_task, repeated_task

    rows, bad_scope, expanded, repeated, first_task, repeated_task = asyncio.run(_with_server(flow))
    assert rows["ok"] is True and len(rows["data"]["rows"]) == 1
    assert bad_scope["ok"] is False and bad_scope["code"] == "rejected"
    assert expanded["ok"] is True and expanded["data"]["items"][0]["uuid"] == first["uuid"]
    assert expanded["data"]["missing"] == ["missing"]
    assert repeated["ok"] is True and repeated["data"]["existing"] == [
        {"kind": "run", "uuid": repeated["data"]["stored"][0]["uuid"]}
    ]
    assert first_task["ok"] is True and len(first_task["data"]["stored"]) == 1
    assert repeated_task["ok"] is True and repeated_task["data"]["stored"] == []
    assert repeated_task["data"]["existing"] == [
        {"kind": "task", "uuid": first_task["data"]["stored"][0]["uuid"]}
    ]


def test_memorize_dispatches_kinds_and_recall_filters_by_hint(tmp_path):
    """四种可写 kind 经 MCP 落库，预置的 Markdown 知识仍可召回。"""
    capability = _build_capability(tmp_path)
    seed_knowledge(
        capability.root,
        KnowledgeRecord(
            topic="grass",
            text="草丛里会遇到野生宝可梦。",
            source=f"{RUN}/{EP}",
            run_id=RUN,
            episode_id=EP,
        ),
    )
    records = [
        {"kind": "act", "payload": _act_payload(step=1)},
        {"kind": "act", "payload": _act_payload(step=2)},
        {"kind": "task", "payload": _task_payload()},
        {"kind": "episode", "payload": _episode_payload()},
    ]

    async def flow(session: Any) -> None:
        body = await _call(session, "memorize", {"records": records})
        assert body["ok"] is True
        assert len(body["data"]["stored"]) == 4

        rejected = await session.call_tool(
            "memorize", {"records": [{"kind": "knowledge", "payload": _knowledge_payload()}]}
        )
        assert rejected.isError is True
        assert "unsupported kind" in rejected.content[0].text

        rows = await _call(session, "index", {"scope": {"episode_id": EP}})
        tasks = rows["data"]["rows"]
        act_rows = await _call(session, "index", {"scope": {"task_id": "t1"}})
        items = await _call(
            session,
            "expand",
            {"ids": [row["id"] for row in act_rows["data"]["rows"]]},
        )
        assert all(item["kind"] == "act" for item in items["data"]["items"])
        assert [item["payload"]["step"] for item in items["data"]["items"]] == [1, 2]
        assert tasks and tasks[0]["kind"] == "task"

        # query 语义：episode / knowledge 命中
        body = await _call(session, "recall", {"query": "草丛", "limit": 8})
        kinds = {item["kind"] for item in body["data"]["items"]}
        assert "knowledge" in kinds

    asyncio.run(_with_server(flow))


def test_dual_path_alignment_capability_vs_server(tmp_path):
    """双路径对齐：进程内直调 MemoryCapability 与经 MCP 调 server 逐字段一致。"""
    capability = _build_capability(tmp_path)
    seed_knowledge(
        capability.root,
        KnowledgeRecord(
            topic="grass",
            text="草丛里会遇到野生宝可梦。",
            source=f"{RUN}/{EP}",
            run_id=RUN,
            episode_id=EP,
        ),
    )
    records = [
        {"kind": "act", "payload": _act_payload(step=1)},
        {"kind": "task", "payload": _task_payload()},
    ]

    async def flow(session: Any) -> list[dict[str, Any]]:
        body = await _call(session, "memorize", {"records": records})
        assert body["ok"] is True
        body = await _call(session, "recall", {"query": "草丛", "limit": 8})
        return body["data"]["items"]

    via_mcp = asyncio.run(_with_server(flow))
    direct = capability.recall(query="草丛", limit=8)

    # 同一份实现（server 只是薄壳委托 capability）——逐字段一致
    assert via_mcp == direct


def test_layer_summary_source_is_written_to_episode_and_run_metadata(tmp_path) -> None:
    capability = _build_capability(tmp_path)
    episode = EpisodeMemory(
        episode_id="episode-source",
        run_id=RUN,
        goal="episode goal",
        steps=0,
        summary="mechanical summary",
        markdown="mechanical summary",
        summary_source="mechanical",
        quality_score=0,
        quality_rationale="mechanical",
        pointers=[],
        index={},
        run_goal="",
        episode_goal_id="",
        acts_used=0,
        termination="",
        reason="",
    )
    run = RunMemory(
        run_id="run-source",
        run_goal="run goal",
        episodes=0,
        succeeded=0,
        summary="empty summary",
        markdown="empty summary",
        summary_source="fallback_empty",
        quality_score=0,
        quality_rationale="empty",
        pointers=[],
        index={},
        campaign_id="default",
        acts_used=0,
        termination="",
        reason="",
    )

    capability.memorize(
        [
            {"kind": "episode", "payload": episode.model_dump()},
            {"kind": "run", "payload": run.model_dump()},
        ]
    )

    episode_store = capability._store("episode")
    run_store = capability._store("run")
    episode_records = episode_store.get_many(episode_store.filter({"summary_source": "mechanical"}))
    run_records = run_store.get_many(run_store.filter({"summary_source": "fallback_empty"}))

    assert len(episode_records) == 1 and episode_records[0][1]["summary_source"] == "mechanical"
    assert len(run_records) == 1 and run_records[0][1]["summary_source"] == "fallback_empty"
