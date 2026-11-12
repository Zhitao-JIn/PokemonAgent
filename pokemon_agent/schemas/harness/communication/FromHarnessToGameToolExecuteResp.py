"""`FromHarnessToGameToolExecuteResp`：`GameTool` → harness 的执行结果。"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .script_outcome import ScriptToolReport


class FromHarnessToGameToolExecuteResp(BaseModel):
    """一次 `execute` 的结果；键动作带稳定性，脚本动作带类型化报告。"""

    settled: bool | None = Field(
        description="键路径的 server 稳定性结果；脚本路径为 None",
    )

    report: ScriptToolReport | None = Field(
        default=None,
        description="世界服务脚本结果；按键为 None",
    )
