"""`settle_task_error`：task 抛错时的收场——记 `task_error`，`AgentError` 兜成 `ERROR` 结算。"""

from __future__ import annotations

from pokemon_agent.errors import AgentError
from pokemon_agent.prompt import ErrorReasonInput, render_text
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendLifecycleErrorReq,
)
from pokemon_agent.schemas.harness.domain import TaskInput, TaskOutput, Termination

from ...task.task_done.fallback import write_fallback_task_memory
from ...task.task_entry import exc_snapshot
from ..episode_runtime import EpisodeRuntime


def settle_task_error(
    deps: EpisodeRuntime, task_input: TaskInput, exc: Exception, *, source: str
) -> TaskOutput:
    """记 `task_error`；`AgentError` 兜成 `ERROR` 结算，别的原样上抛。

    `steps_used` 来自 task runtime 的按键计数器：动作已经做出去了，下一个 task 的
    键号基数得跟着往后挪，否则帧号会重。
    source：接住异常的位置（`"episode.act"`），
        记进 `task_error` 的 `meta.source`。
    """
    task_id = task_input.task_id
    presses = deps.task.presses
    deps.trace.append(
        FromHarnessToTraceToolAppendLifecycleErrorReq(
            kind=TraceKind.TASK_ERROR,
            meta={
                "source": source,
                "episode_id": task_input.episode_id,
                "task_id": task_id,
                "step": presses + 1,
            },
            error=exc_snapshot(exc),
        )
    )
    if not isinstance(exc, AgentError):
        raise exc
    reason = render_text(
        deps.prompt_renderer, ErrorReasonInput(kind="error_reason", context="task")
    ).reason
    memory = write_fallback_task_memory(
        deps.task, task_input, cause="graph_error", acts=[], original_error=exc
    )
    return TaskOutput(
        task_goal_id=task_input.goal.goal_id,
        task_id=task_id,
        termination=Termination.ERROR,
        judge_reason=reason,
        reason=reason,
        steps_used=presses,
        memory=memory,
    )


__all__ = ["settle_task_error"]
