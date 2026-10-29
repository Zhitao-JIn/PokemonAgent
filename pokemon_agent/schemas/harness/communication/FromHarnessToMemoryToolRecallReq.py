"""`FromHarnessToMemoryToolRecallReq`：harness → `MemoryTool` 的统一回忆请求。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class FromHarnessToMemoryToolRecallReq(BaseModel):
    """**统一回忆口**：不指定记忆种类——分族检索后融合排序（MCP 化定案 2026-09-29）。

    `query` 必须非空，仅用于 knowledge 语义检索。
    """

    query: str = Field(min_length=1, description="knowledge 语义检索文本")
    limit: int | None = Field(default=8, ge=1, description="融合后返回的条数上限；null 不截断")
