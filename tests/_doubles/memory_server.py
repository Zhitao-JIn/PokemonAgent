"""真 memory server 的共用内存传输夹具，不占用端口、不调用真实模型。"""

from __future__ import annotations

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from pokemon_agent.mcp_servers import memory_server
from pokemon_agent.mcpclient.client import McpClient
from pokemon_agent.mcpclient.memory_local import MemoryTool
from pokemon_agent.mcpclient.memory_tool import MemoryMcpTool
from pokemon_agent.memory.recall import MemoryCapability
from tests._doubles.meilisearch_server import fake_knowledge_store

if TYPE_CHECKING:
    from mcp import ClientSession


class InMemoryClient(McpClient):
    """仅替换传输；同步门面、线程循环和 SDK tool 调用均用真实实现。"""

    @asynccontextmanager
    async def _session_context(self) -> AsyncIterator[ClientSession]:
        async with create_connected_server_and_client_session(
            memory_server.mcp._mcp_server
        ) as session:
            yield session


@contextmanager
def memory_server_context(
    memory_root: Path,
) -> Iterator[tuple[MemoryCapability, MemoryTool]]:
    """临时注入真能力与内存传输，退出时关闭客户端并恢复服务端全局；不可并行。"""
    with pytest.MonkeyPatch.context() as patch:
        server_instance = FastMCP("test-memory")
        server_instance.tool()(memory_server.recall)
        server_instance.custom_route("/health", methods=["GET"])(memory_server.health)
        patch.setattr(memory_server, "mcp", server_instance)
        patch.setattr(memory_server, "_capability", None)
        server = MemoryCapability(knowledge_store=fake_knowledge_store(memory_root))
        memory_server.start(server)
        client = InMemoryClient("in-memory", request_timeout=300.0)
        try:
            client.start()
            yield server, MemoryTool(MemoryMcpTool(client))
        finally:
            client.stop()


@pytest.fixture
def remote(tmp_path: Path) -> Iterator[tuple[MemoryCapability, MemoryTool]]:
    """每例隔离服务端记忆根。"""
    with memory_server_context(tmp_path / "server") as connected:
        yield connected
