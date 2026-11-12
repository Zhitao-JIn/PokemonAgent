"""`summarize_task`：把本 task 的 ActMemory（带正/负标）蒸成一条 TaskMemory，写 `reason` 与
`memory`（刚写进去的那一条，交父层增量吸收）。

`reason` 只在这里由 LLM 产出（`EpisodeSummary.reason`，进 `TaskMemory.reason`）。
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.errors import MaxRetriesExceeded
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSummarizeTaskReq,
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendCallExhaustedReq,
    FromHarnessToTraceToolAppendCallReq,
    FromHarnessToTraceToolAppendWriteTaskReq,
)

from ..task_runtime import TaskRuntime
from ..task_state import TaskState, task_prompt_knowledge


def summarize_task(
    state: TaskState, runtime: Runtime[TaskRuntime], *, source: str = "summarize_task"
) -> dict[str, Any]:
    """问 task_summarizer → 落 TaskMemory → 返回 `{"reason": …, "memory": …}`。

    `memory` 是**刚写进库的那条**（父层增量吸收的 `carried` 来源）；`memorize`
    报 `existing`（库里已有同 task 的一条）时交 `None`——那时"刚写进去的"不存在，
    父层按 id 补读。

    前置条件：`done`、`termination` 非空、`act_memories` 非空。
    """
    assert state.done and state.termination is not None, "summarize_task before the task finished"
    assert state.task_ctx.working_set, "summarize_task 不该在没有 ActMemory 时被调到"
    deps = runtime.context
    meta = {
        "source": source,
        "episode_id": state.episode_id,
        "task_id": state.task_id,
        "step": state.step + 1,
    }
    req = FromHarnessToBrainToolSummarizeTaskReq(
        entries=state.task_ctx.working_set,
        task_goal_id=state.goal.goal_id,
        task_id=state.task_id,
        episode_id=state.episode_id,
        run_id=state.run_id,
        goal=state.goal.goal,
        # 判据 / 知识 / 背景与该层最后一次判定同源（`review_and_judge._request`），
        # 同层 judge 与 summarize 的前缀才能逐字节相同。
        success_criteria=state.goal.success_criteria,
        knowledge="\n\n".join(task_prompt_knowledge(state)),
        task_background=state.task_ctx.background,
        termination=state.termination,
        judge_reason=state.judge_reason,
        steps_used=state.step,
        max_steps=deps.config.budget.task_max_steps,
    )

    # 步骤 1：蒸馏；耗尽时记整条账 + call_exhausted 后上抛。
    try:
        distilled = deps.task_summarizer.summarize_task(req)
    except MaxRetriesExceeded as exc:
        deps.trace.append(
            FromHarnessToTraceToolAppendCallReq(
                kind=TraceKind.SUMMARIZE_TASK_CALL, meta=meta, calls=list(exc.calls)
            )
        )
        deps.trace.append(
            FromHarnessToTraceToolAppendCallExhaustedReq(
                kind=TraceKind.CALL_EXHAUSTED, meta=meta, link="summarize_task"
            )
        )
        raise
    deps.trace.append(
        FromHarnessToTraceToolAppendCallReq(
            kind=TraceKind.SUMMARIZE_TASK_CALL, meta=meta, calls=distilled.calls
        )
    )

    # 步骤 2：落库记账，交出 reason 与刚写进去的那条（父层增量吸收的来源）。
    written = deps.memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[
                FromHarnessToMemoryToolMemorizeRecord(
                    kind="task", payload=distilled.memory.model_dump()
                )
            ]
        )
    )
    deps.trace.append(
        FromHarnessToTraceToolAppendWriteTaskReq(
            kind=TraceKind.WRITE_TASK_MEMORY, meta=meta, memory=distilled.memory
        )
    )
    return {
        "reason": distilled.memory.reason,
        # `existing` 非空 = 库里已有这一条（本次没写进去）：携带"我刚写的那个"就是撒谎，
        # 交 None 让父层按 id 补读（spec D8）。
        "memory": None if written.existing else distilled.memory,
    }


__all__ = ["summarize_task"]
