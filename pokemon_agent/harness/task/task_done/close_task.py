"""`close_task`：从终态派生 `TaskOutput`，写 `output`（`task_entry.close` 取走），落 `task_end`。

结算里带上 `state.memory`（本 task 刚写进库的那条，父层增量吸收的来源）；
异常摘要 / 空章时它是 None，父层按 id 补读。
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendTaskEndReq,
)
from pokemon_agent.schemas.harness.domain import TaskOutput

from ..task_runtime import TaskRuntime
from ..task_state import TaskState


def close_task(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    """前置条件：`done` 且 `termination` 非空。"""
    assert state.done and state.termination is not None, "close_task before the task finished"
    output = TaskOutput(
        task_goal_id=state.goal.goal_id,
        task_id=state.task_id,
        termination=state.termination,
        judge_reason=state.judge_reason,
        reason=state.reason,
        steps_used=state.step,
        memory=state.memory,
        acts=state.task_ctx.working_set,
    )
    runtime.context.trace.append(
        FromHarnessToTraceToolAppendTaskEndReq(
            kind=TraceKind.TASK_END,
            meta={
                "source": "close_task",
                "episode_id": state.episode_id,
                "task_id": state.task_id,
                "step": state.step + 1,
            },
            outcome_task=output,
        )
    )
    return {"output": output}


__all__ = ["close_task"]
