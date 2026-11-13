"""task 图的**图外侧门**：`begin_task`（装配初值）/ `run_task`（进图取结算）/ `close`。

与 `episode_entry` / `run_entry` 同形：父层的 `act` 只调 `run_task`，
不直接 `invoke` 子图——初值装配与结算取出各只有这一处实现。
"""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any

from langgraph.graph.state import CompiledStateGraph

from pokemon_agent.errors import AgentError
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendLifecycleErrorReq,
    FromHarnessToTraceToolAppendTaskStartReq,
)
from pokemon_agent.schemas.harness.domain import TaskInput, TaskOutput, Termination
from pokemon_agent.schemas.memory import ActMemory

from .task_runtime import TaskRuntime
from .task_state import TaskState

NODES_PER_DECISION = 3
"""一圈决策烧掉的节点数：`perceive → review_and_judge → plan_*`（组合格只算一格）。

图拓扑决定，不是实验旋钮。
"""

NODES_PER_PRESS = 1
"""一圈执行烧掉的节点数：`act`（task 层只按键）。图拓扑决定，不是实验旋钮。"""

RECURSION_MARGIN = 20
"""图引擎自身开销 + 收尾分支（最多 5 个节点）的余量。"""


def begin_task(deps: TaskRuntime, task_input: TaskInput) -> TaskState:
    """写 `task_start`，把 `TaskInput` 装成进图初值。不取帧：开局帧由图内 perceive 取。"""
    assert task_input.goal.max_steps > 0, "task max_steps must be > 0"
    deps.presses = 0

    # 步骤 1：开局账。账面步号 dispatch 落 0（0928 定稿：圈号语义，每圈取帧 +1）；
    # content.total_acts 保留局内累计键数快照（记忆 / 帧槽键控用，与账面步号解耦）。
    deps.trace.append(
        FromHarnessToTraceToolAppendTaskStartReq(
            kind=TraceKind.TASK_START,
            meta={
                "source": "task_entry.begin_task",
                "episode_id": task_input.episode_id,
                "task_id": task_input.task_id,
                "step": 0,
            },
            task=task_input.goal,
            task_goal_id=task_input.goal.goal_id,
            total_acts=task_input.total_acts,
        )
    )

    # 步骤 2：组装初始状态。
    state = TaskState(
        run_id=task_input.run_id,
        episode_id=task_input.episode_id,
        goal=task_input.goal,
        task_id=task_input.task_id,
        total_acts=task_input.total_acts,
        knowledge=task_input.knowledge,
        actions_budget=task_input.actions_budget,
        remaining_s=task_input.remaining_s,
    )
    return state


def task_budget(max_steps: int) -> int:
    """task 图的 `recursion_limit`：键预算 × 每键节点数 + 余量（贴身闸）。"""
    return max_steps * (NODES_PER_DECISION + NODES_PER_PRESS) + RECURSION_MARGIN


def exc_snapshot(exc: Exception) -> str:
    """异常的字符串快照（`task_error` 的 `error` 字段只吃文本；episode 层 `act` 用）。"""
    return f"{type(exc).__name__}: {exc}"


def run_task(deps: TaskRuntime, graph: CompiledStateGraph, *, task_input: TaskInput) -> TaskOutput:
    """跑完一个 task：正常出口取图内结算，异常出口摘要后返回 `ERROR` 结算。"""
    state = begin_task(deps, task_input)
    latest_state = state
    try:
        config = {"recursion_limit": task_budget(deps.config.budget.task_max_steps)}
        stream = getattr(graph, "stream", None)
        if callable(stream):
            final = None
            for snapshot in stream(state, config, context=deps, stream_mode="values"):
                final = snapshot
                latest_state = TaskState.model_validate(snapshot)
            if final is None:
                final = state.model_dump()
        else:
            final = graph.invoke(state, config, context=deps)
            latest_state = TaskState.model_validate(final)
        return close(final, task_input, hard_limit=deps.config.budget.task_max_steps)
    except AgentError as exc:
        return _settle_task_error(deps, task_input, exc, latest_state)


def _settle_task_error(
    deps: TaskRuntime, task_input: TaskInput, exc: Exception, failed_state: TaskState
) -> TaskOutput:
    """Summarize persisted acts as an error task, using mechanical memory only as fallback."""
    from pokemon_agent.prompt import ErrorReasonInput, render_text

    from .task_done.fallback import read_task_acts, write_fallback_task_memory
    from .task_done.summarize_task import summarize_task

    try:
        acts: list[ActMemory] = read_task_acts(deps, task_input.run_id, task_input.task_id)
    except Exception:
        acts = []
        logging.getLogger(__name__).exception("reading task acts failed")

    safe_reason = render_text(
        deps.prompt_renderer, ErrorReasonInput(kind="error_reason", context="task")
    ).reason
    reason = safe_reason
    error_state = TaskState(
        run_id=task_input.run_id,
        episode_id=task_input.episode_id,
        goal=task_input.goal,
        task_id=task_input.task_id,
        total_acts=task_input.total_acts,
        knowledge=task_input.knowledge,
        step=len(acts),
        task_ctx=failed_state.task_ctx.model_copy(update={"working_set": acts}),
        termination=Termination.ERROR,
        judge_reason=safe_reason,
    )
    if acts:
        try:
            summary = summarize_task(
                error_state, SimpleNamespace(context=deps), source="task_entry.error_summary"
            )
            reason = str(summary["reason"])
        except Exception as summary_error:
            logging.getLogger(__name__).exception("error task summary failed")
            write_fallback_task_memory(
                deps,
                task_input,
                cause="summary_retries_exhausted",
                original_error=summary_error,
            )
            reason = render_text(
                deps.prompt_renderer, ErrorReasonInput(kind="error_reason", context="summary")
            ).reason
    else:
        write_fallback_task_memory(
            deps,
            task_input,
            cause="graph_error",
            original_error=exc,
        )

    deps.trace.append(
        FromHarnessToTraceToolAppendLifecycleErrorReq(
            kind=TraceKind.TASK_ERROR,
            meta={
                "source": "task_entry.settle_error",
                "episode_id": task_input.episode_id,
                "task_id": task_input.task_id,
                "step": len(acts) + 1,
            },
            error=f"异常退出：{exc_snapshot(exc)}",
        )
    )
    from .task_done.close_task import close_task

    closed = close_task(
        error_state.model_copy(update={"reason": reason}), SimpleNamespace(context=deps)
    )
    return closed["output"]


def close(final: dict[str, Any], task_input: TaskInput, *, hard_limit: int) -> TaskOutput:
    """取出 `close_task` 写好的结算，并断言键数没有越过预算。"""
    state = TaskState.model_validate(final)
    assert state.output is not None, "task graph ended without close_task"
    assert state.output.steps_used <= hard_limit, (
        f"task ran {state.output.steps_used} keys > configured_limit={hard_limit}"
    )
    return state.output


__all__ = ["begin_task", "close", "exc_snapshot", "run_task", "task_budget"]
