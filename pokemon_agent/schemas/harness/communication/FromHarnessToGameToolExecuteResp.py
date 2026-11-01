"""`FromHarnessToGameToolExecuteResp`：`GameTool` → harness 的执行结果。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class FromHarnessToGameToolExecuteResp(BaseModel):
    """一次 `execute` 的结果；脚本动作的 report 是标准 MCP `CallToolResult`。"""

    report: dict[str, Any] | None = Field(
        default=None,
        description="标准 MCP `CallToolResult`；按键为 None",
    )
