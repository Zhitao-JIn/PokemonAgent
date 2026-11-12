"""`detect_stall`：比较"新帧机械状态 + 这一个动作"与上一个，累计 `stall_count`。
脚本动作按结果比：没执行到位的脚本不论参数一律按"脚本名 + 结局码"算同一个无效动作；
执行到位的带上结果那一句（战斗里同一招连出，双方 HP 在变就不算停摆）。

算数与判断分离：阈值（`loop.act_stall_limit`）只由 `review_and_judge` 读。
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.brain import Action
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendCheckStallReq,
)
from pokemon_agent.schemas.memory import ActMemory
from pokemon_agent.world import FrameObservation

from ..task_runtime import TaskRuntime
from ..task_state import TaskState


def compute_stall(
    after: FrameObservation,
    action: Action,
    prev_key: str | None,
    prev_count: int,
    outcome: ActMemory.CallToolResult | None = None,
) -> tuple[str, int]:
    """纯函数：这一个动作的停摆键与连续计数（与上一个相同则 +1，否则归 1）。

    outcome：上一动作是脚本时的结构化结局；按键为 None。
    """
    if outcome is None or action.script is None:
        tail = action.describe()
    elif not _script_ok(outcome):
        tail = f"{action.script.name} → {_script_code(outcome)}"
    else:
        detail = _script_detail(outcome)
        tail = f"{action.script.name} → {_script_code(outcome)}"
        if detail:
            tail += f"：{detail}"
    key = f"{after.stall_key()}|{after.scene.value}|{tail}"
    count = prev_count + 1 if prev_key == key else 1
    return key, count


def _script_payload(outcome: ActMemory.CallToolResult) -> dict[str, Any]:
    """取脚本服务的业务 envelope；MCP 协议状态留在 CallToolResult 外层。"""
    return outcome.structured_content or {}


def _script_ok(outcome: ActMemory.CallToolResult) -> bool:
    if outcome.is_error:
        return False
    payload = _script_payload(outcome)
    data = payload.get("data")
    return (
        bool(data.get("ok", payload.get("ok", False)))
        if isinstance(data, dict)
        else bool(payload.get("ok", False))
    )


def _script_code(outcome: ActMemory.CallToolResult) -> str:
    if outcome.is_error:
        return "mcp_error"
    payload = _script_payload(outcome)
    data = payload.get("data")
    if isinstance(data, dict):
        return str(data.get("code", payload.get("code", "")))
    return str(payload.get("code", ""))


def _script_detail(outcome: ActMemory.CallToolResult) -> str:
    if outcome.is_error:
        return " ".join(
            str(block.get("text", "")) for block in outcome.content if block.get("type") == "text"
        )
    payload = _script_payload(outcome)
    data = payload.get("data")
    if isinstance(data, dict):
        return str(data.get("summary") or data.get("reason") or payload.get("error") or "")
    return str(payload.get("summary") or payload.get("reason") or payload.get("error") or "")


def detect_stall(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    """没有新帧（首圈）则不写；否则写 `stall_key` / `stall_count` 并记账。"""
    if state.action is None:
        return {}
    assert state.after_observation is not None, "sense 没有产出新帧"
    key, count = compute_stall(
        state.after_observation,
        state.action,
        state.stall_key,
        state.stall_count,
        state.last_outcome,
    )
    runtime.context.trace.append(
        FromHarnessToTraceToolAppendCheckStallReq(
            kind=TraceKind.CHECK_STALL,
            meta={
                "source": "detect_stall",
                "episode_id": state.episode_id,
                "task_id": state.task_id,
                "step": state.step + 1,
            },
            stall_key=key,
            stall_count=count,
        )
    )
    return {"stall_key": key, "stall_count": count}


__all__ = ["compute_stall", "detect_stall"]
