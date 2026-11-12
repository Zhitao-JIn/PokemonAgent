"""`MemoryToolPort` 的实现：Harness 和记忆库之间那层门面。**不碰世界。**

本类通过 `MemoryMcpTool` 调用 `recall` / `memorize` / `index` / `run_exists` / `expand` 五项能力，
并负责 Port 信封与远程裸返回之间的转换。调用方**不显式指定
记忆种类**，种类由产生方天然决定、由分族规则圈定（同 chooser 的统一动作掩码）。

**能力实现位于 memory server**，本类只通过 `MemoryMcpTool` 访问 MCP，
负责 Port 信封与远程能力裸返回之间的转换。

六族记忆的读写语义（随迁的领域规则，实现细节见 `memory/recall.py`）：

    act（单步情景）      等值筛（episode_id）+ step 数值升序
    task（一层一条）     等值筛（episode_id）+ total_acts 升序
    episode（跨局摘要）  hint 等值筛（run_id/episode_id）自然序 / query 语义 rank
    run（整次摘要）      runs=all 全部读出，按 run_id 自然序；按 run 落盘
    knowledge（先验）    纯语义检索（BM25 + 向量 + reranker），由离线文件维护
"""

from __future__ import annotations

from pokemon_agent.mcpclient.memory_tool import MemoryMcpTool
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolIndexResp,
    FromHarnessToMemoryToolMemorizedRecord,
    FromHarnessToMemoryToolMemorizeReq,
    FromHarnessToMemoryToolMemorizeResp,
    FromHarnessToMemoryToolRecallItem,
    FromHarnessToMemoryToolRecallReq,
    FromHarnessToMemoryToolRecallResp,
    FromHarnessToMemoryToolRunExistsReq,
    FromHarnessToMemoryToolRunExistsResp,
)
from pokemon_agent.schemas.memory import MemoryIndexRow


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

    # ---- 能力面：统一回忆 / 统一记忆 ----

    def recall(self, req: FromHarnessToMemoryToolRecallReq) -> FromHarnessToMemoryToolRecallResp:
        """统一回忆口：委托 `MemoryMcpTool.recall`，信封组装回 Port 类型。"""
        items = self._client.recall(query=req.query, limit=req.limit)
        return FromHarnessToMemoryToolRecallResp(
            items=[FromHarnessToMemoryToolRecallItem(**item) for item in items]
        )

    def memorize(
        self, req: FromHarnessToMemoryToolMemorizeReq
    ) -> FromHarnessToMemoryToolMemorizeResp:
        """统一记忆口：委托 `MemoryMcpTool.memorize`，信封组装回 Port 类型。"""
        stored, existing = self._client.memorize(
            records=[record.model_dump() for record in req.records]
        )
        return FromHarnessToMemoryToolMemorizeResp(
            stored=[FromHarnessToMemoryToolMemorizedRecord(**s) for s in stored],
            existing=[FromHarnessToMemoryToolMemorizedRecord(**s) for s in existing],
        )

    def index(self, req: FromHarnessToMemoryToolIndexReq) -> FromHarnessToMemoryToolIndexResp:
        rows = self._client.index(req.scope)
        return FromHarnessToMemoryToolIndexResp(rows=[MemoryIndexRow(**row) for row in rows])

    def run_exists(
        self, req: FromHarnessToMemoryToolRunExistsReq
    ) -> FromHarnessToMemoryToolRunExistsResp:
        return FromHarnessToMemoryToolRunExistsResp(exists=self._client.run_exists(req.run_id))

    def expand(self, req: FromHarnessToMemoryToolExpandReq) -> FromHarnessToMemoryToolExpandResp:
        items, missing = self._client.expand(req.ids)
        return FromHarnessToMemoryToolExpandResp(
            items=[FromHarnessToMemoryToolRecallItem(**item) for item in items], missing=missing
        )
