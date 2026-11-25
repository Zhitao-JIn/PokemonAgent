"""静态知识召回的 MCP 门面。"""

from __future__ import annotations

from typing import Any

from pokemon_agent.mcpclient.client import McpClient


class MemoryMcpTool:
    """经 MCP 调 memory server 的能力门面。"""

    def __init__(self, client: McpClient) -> None:
        self._client = client

    @property
    def registry(self) -> list[str]:
        """server 注册表暴露的能力名清单。"""
        return self._client.registry

    def recall(
        self,
        query: str,
        limit: int | None = 8,
    ) -> list[dict[str, Any]]:
        """统一回忆口：返回混合条目；limit 为 null 时不截断，省略时上限为 8。"""
        envelope = self._client.call_tool_sync("recall", {"query": query, "limit": limit})
        assert envelope["ok"], f"recall failed: {envelope['code']} {envelope['error']}"
        return envelope["data"]["items"]
