"""`FromHarnessToGameToolExecuteResp`：`GameTool` → harness 的执行结果。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class FromHarnessToGameToolExecuteResp(BaseModel):
    """一次 `execute` 的结果；键动作带稳定性，脚本动作带标准 MCP `CallToolResult`。"""

    settled: bool | None = Field(
        description="键路径的 server 稳定性结果；脚本路径为 None",
    )

    report: dict[str, Any] | None = Field(
        default=None,
        description="标准 MCP `CallToolResult`；按键为 None",
    )
