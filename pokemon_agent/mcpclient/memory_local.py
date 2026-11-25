"""静态知识召回的 MCP 门面。"""

from __future__ import annotations

from pokemon_agent.mcpclient.memory_tool import MemoryMcpTool
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolRecallItem,
    FromHarnessToMemoryToolRecallReq,
    FromHarnessToMemoryToolRecallResp,
)


class MemoryTool:
    """`MemoryToolPort` 的 MCP 信封适配层，能力逻辑由服务端执行。"""

    def __init__(self, client: MemoryMcpTool) -> None:
        """注入已连接的 MCP 门面；调用方负责客户端的启动与关闭。"""
        self._client = client

    @classmethod
    def build(
        cls,
        *,
        memory_server_url: str,
        request_timeout: float,
        memory_space: str | None,
    ) -> MemoryTool:
        """连接 memory server；空地址抛 ValueError，传输失败向上传递。

        地址必须非空；`memory_space=None` 时不发送评测空间请求头。
        本方法启动客户端但不探活，装配点负责在 run 开始前检查 /health。
        """
        if not memory_server_url.strip():
            raise ValueError("memory 只经 MCP：请在配置里设 services.memory_server_url")

        from pokemon_agent.mcpclient.client import McpClient, mcp_endpoint

        headers = {"x-eval-space": memory_space} if memory_space is not None else None
        client = McpClient(
            mcp_endpoint(memory_server_url), request_timeout=request_timeout, headers=headers
        )
        client.start()
        return cls(MemoryMcpTool(client))


    def recall(self, req: FromHarnessToMemoryToolRecallReq) -> FromHarnessToMemoryToolRecallResp:
        """统一回忆口：委托 `MemoryMcpTool.recall`，信封组装回 Port 类型。"""
        items = self._client.recall(query=req.query, limit=req.limit)
        return FromHarnessToMemoryToolRecallResp(
            items=[FromHarnessToMemoryToolRecallItem(**item) for item in items]
        )
