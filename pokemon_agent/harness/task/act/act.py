"""`act`：执行 `plan_task` 产出的那**一个键或一条脚本**，推进世界，决策数 +1。
**只有它推进世界。**

`settle=True` 恒定（键）：每键之后都要判停与决策，那一帧必须等世界走完。脚本由
world 执行到底，终态报告、结局和逐键观察留给下一轮决策与记忆。
脚本一次调用占 harness 账一步（内部 N 键不展开，P5 定案）。
感知新帧、停摆与 ActMemory 都在下一圈的 `perceive`；`action` 留在 state 上给它消费。
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.schemas.harness import (
    FromHarnessToGameToolExecuteReq,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendActCallReq,
    FromHarnessToTraceToolAppendWarningReq,
    TraceMeta,
)
from pokemon_agent.schemas.harness.communication.script import (
    ScriptToolReport,
)
from pokemon_agent.schemas.memory import ActMemory

from ..task_runtime import TaskRuntime
from ..task_state import TaskState
from .model_report import model_report


def act(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    """执行 `state.action`（一个键或一条脚本），`step+1`。

    `action` 留给下一圈 perceive 消费。
    前置条件：`state.action` 非空（`plan_task` 写的）。
    后置条件：脚本时保留终态报告、结局与观察；按键时结局为空、观察为空列表。
    """
    deps = runtime.context
    assert state.action is not None, "act before plan_task"
    before = state.task_ctx.observation

    # 步骤 1：按 `before` 这份观测执行（settle 恒 True：每键都是决策尾）。
    resp = deps.game.execute(
        FromHarnessToGameToolExecuteReq(action=state.action, observation=before, settle=True)
    )
    deps.presses += 1

    # 步骤 2：记 act_call（key/script 两形），决策数 +1。
    # 账面步号 = 圈号（state.step 尚未自增，+1 即本圈帧号，0928 定稿）。
    meta: TraceMeta = {
        "source": "act",
        "episode_id": state.episode_id,
        "task_id": state.task_id,
        "step": state.step + 1,
    }
    if state.action.script is not None:
        assert resp.report is not None, "script execution must return a report"
        return _script_result(state, deps, resp.report, meta)
    deps.trace.append(
        FromHarnessToTraceToolAppendActCallReq(
            kind=TraceKind.ACT_CALL, meta=meta, action=state.action
        )
    )
    if resp.settled is False:
        deps.trace.append(
            FromHarnessToTraceToolAppendWarningReq(
                kind=TraceKind.WARNING,
                meta=meta,
                warning_code="key_unsettled",
                warning_detail=str(state.step + 1),
            )
        )
    return {
        "step": state.step + 1,
        "last_report": None,
        "last_outcome": None,
        "last_observations": [],
    }


__all__ = ["act"]


def _script_result(
    state: TaskState, deps: TaskRuntime, report: ScriptToolReport, meta: TraceMeta
) -> dict[str, Any]:
    """记完整报告与未稳定观测 warning，再将可见投影交给后续决策与记忆。"""
    assert state.action is not None
    structured = report.get("structuredContent")
    data = structured["data"] if structured is not None else None
    deps.trace.append(
        FromHarnessToTraceToolAppendActCallReq(
            kind=TraceKind.ACT_CALL, meta=meta, action=state.action, report=report
        )
    )
    observations = [
        ActMemory.Observation.StepObs.model_validate(item)
        for item in (data.get("observations", []) if data is not None else [])
    ]
    unsettled_steps = [
        str(observation.step) for observation in observations if not observation.settled
    ]
    if unsettled_steps:
        deps.trace.append(
            FromHarnessToTraceToolAppendWarningReq(
                kind=TraceKind.WARNING,
                meta=meta,
                warning_code="observation_unsettled",
                warning_detail=",".join(unsettled_steps),
            )
        )
    visible_report = model_report(report)
    return {
        "step": state.step + 1,
        "last_report": visible_report,
        "last_outcome": ActMemory.CallToolResult.model_validate(visible_report),
        "last_observations": observations,
    }
