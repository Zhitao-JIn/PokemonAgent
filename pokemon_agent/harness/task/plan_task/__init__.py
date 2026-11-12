"""`plan_task` 格（task 层）：问 chooser 要一个动作并写入 `state.action`。

素材：RAM 档观测、受限动作空间、本 task 目标、ActMemory 与上一脚本结果。
按键与脚本动作都原样交出。

失败契约同 judge：重试耗尽落整条账 + `CALL_EXHAUSTED`（`link="choose"`）后原样上抛。
账：`choose_call`（MODEL_CALL）+ `choose_verdict`（LLM_OUTCOME）。
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.brain import Action, Goal
from pokemon_agent.errors import MaxRetriesExceeded
from pokemon_agent.schemas.harness import (
    AuditVerdict,
    FromHarnessToBrainToolChooseOnceReq,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendCallExhaustedReq,
    FromHarnessToTraceToolAppendCallReq,
    FromHarnessToTraceToolAppendChooseVerdictReq,
)

from ...planning_budgets import shared_budgets, task_budgets
from ..task_runtime import TaskRuntime
from ..task_state import TaskState, task_prompt_knowledge


def plan_task(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    """选择一项动作并记调用/结论账；调用方保证perceive已装好观测和动作空间。

    失败时保留所有尝试账并抛MaxRetriesExceeded；成功返回一键或一个脚本。
    """
    deps = runtime.context
    assert state.task_ctx.observation is not None, "plan_task before perceive"
    assert state.task_ctx.action_space is not None, "plan_task without an action space"
    meta = {
        "source": "plan_task",
        "episode_id": state.episode_id,
        "task_id": state.task_id,
        "step": state.step + 1,
    }
    action = _choose(deps, _request(state, deps), meta)
    deps.trace.append(
        FromHarnessToTraceToolAppendChooseVerdictReq(
            kind=TraceKind.CHOOSE_VERDICT, meta=meta, action=action
        )
    )
    return {"action": action}


def _request(state: TaskState, deps: TaskRuntime) -> FromHarnessToBrainToolChooseOnceReq:
    """转换当前素材并保留history原列表；配置与父级建议分别传递。"""
    history = state.task_ctx.working_set
    req = FromHarnessToBrainToolChooseOnceReq(
        budget_context=task_budgets(
            deps.config.budget,
            advice=state.goal.max_steps,
            actions=state.step,
        )
        + shared_budgets(
            deps.config.budget,
            action_limit=state.actions_budget,
            actions=state.step,
            remaining_s=state.remaining_s,
        ),
        goals=[Goal(goal=state.goal.goal, success_criteria=state.goal.success_criteria)],
        obs=state.task_ctx.observation,
        space=state.task_ctx.action_space,
        memories=history,
        task_background=state.task_ctx.background,
        last_outcome=state.last_outcome,
        knowledge="\n\n".join(task_prompt_knowledge(state)),
        human_note=(
            state.last_judge.note
            if state.last_judge is not None and state.last_judge.audit is AuditVerdict.OVERTURN
            else ""
        ),
    )
    req.memories = history
    return req


def _choose(
    deps: TaskRuntime, req: FromHarnessToBrainToolChooseOnceReq, meta: dict[str, object]
) -> Action:
    """一次逻辑选择的全部调用先落盘；耗尽另记错误账再原样抛出。"""
    try:
        response = deps.chooser.choose(req)
    except MaxRetriesExceeded as exc:
        deps.trace.append(
            FromHarnessToTraceToolAppendCallReq(
                kind=TraceKind.CHOOSE_CALL, meta=meta, calls=list(exc.calls)
            )
        )
        deps.trace.append(
            FromHarnessToTraceToolAppendCallExhaustedReq(
                kind=TraceKind.CALL_EXHAUSTED, meta=meta, link="choose"
            )
        )
        raise
    deps.trace.append(
        FromHarnessToTraceToolAppendCallReq(
            kind=TraceKind.CHOOSE_CALL, meta=meta, calls=response.calls
        )
    )
    return response.action


__all__ = ["plan_task"]
