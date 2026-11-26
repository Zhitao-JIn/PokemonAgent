"""memory server 能力面（静态知识 recall）的 in-memory 端到端测试。

929 起默认注册表只暴露 `recall`（静态知识召回），动态记忆路径已整体移除。
这里钉住两件事：

1. 默认注册表暴露且只暴露 `recall`；
2. 经 MCP 调 server 与进程内直调 `MemoryCapability.recall` 同输入结果一致。

不连网、不碰模拟器、不调真模型；transport 用 SDK 的 in-memory 通道
（`create_connected_server_and_client_session`）。
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

from mcp.shared.memory import create_connected_server_and_client_session

from pokemon_agent.mcp_servers import memory_server
from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.schemas.memory import KnowledgeRecord
from tests._doubles.knowledge import seed_knowledge
from tests._doubles.meilisearch_server import fake_knowledge_store






# ---- 记录构造（各 kind 的最小合法 payload） ----

RUN = "r1"
EP = "e1"








def _knowledge_payload(
    topic: str = "grass", text: str = "草丛里会遇到野生宝可梦。"
) -> dict[str, Any]:
    return {"topic": topic, "text": text, "source": f"{RUN}/{EP}", "run_id": RUN, "episode_id": EP}


# ---- harness：能力注入 + in-memory 通道 ----


def _build_capability(tmp_path: Any) -> MemoryCapability:
    cap = MemoryCapability(knowledge_store=fake_knowledge_store(tmp_path))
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


def test_registry_exposes_only_static_knowledge_recall(tmp_path):
    """默认注册表暴露静态知识召回。"""
    _build_capability(tmp_path)

    async def flow(session: Any) -> list[str]:
        tools = await session.list_tools()
        return sorted(t.name for t in tools.tools)

    assert asyncio.run(_with_server(flow)) == ["recall"]

def test_recall_matches_the_injected_knowledge_backend(tmp_path):
    capability = _build_capability(tmp_path)
    seed_knowledge(tmp_path, KnowledgeRecord(**_knowledge_payload()))
    expected = capability.recall("草丛", 3)
    assert expected

    async def flow(session):
        return await _call(session, "recall", {"query": "草丛", "limit": 3})

    assert asyncio.run(_with_server(flow))["data"]["items"] == expected
