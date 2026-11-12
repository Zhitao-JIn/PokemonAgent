"""`summarize_episode`：本局 TaskMemory →  一条 EpisodeMemory；写 `reason` / `memory`。

`reason` 只在这里由 LLM 产出（`EpisodeSummary.reason`）；`memory` 是刚写进库的那条，
供 run 层增量吸收。
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.errors import MaxRetriesExceeded
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSummarizeReq,
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendCallExhaustedReq,
    FromHarnessToTraceToolAppendCallReq,
    FromHarnessToTraceToolAppendWriteEpisodeReq,
)

from ..episode_runtime import EpisodeRuntime
from ..episode_state import EpisodeRunState, current_goal, current_knowledge
from .fallback import write_fallback_episode_memory


def summarize_episode(state: EpisodeRunState, runtime: Runtime[EpisodeRuntime]) -> dict[str, Any]:
    """问 summarizer → 落 EpisodeMemory → 返回 `{"reason": …, "memory": …}`。

    `memory` 是**刚写进库的那条**（run 层增量吸收的 `carried` 来源）；`memorize`
    报 `existing` 时交 `None`，父层按 id 补读。

    前置条件：`done`、`termination` 非空、`ep_ctx.working_set` 非空。
    """
    assert state.done and state.termination is not None, (
        "summarize_episode before the episode finished"
    )
    assert state.ep_ctx.working_set, "summarize_episode 不该在没有 task 记忆时被调到"
    deps = runtime.context
    meta = {
        "source": "summarize_episode",
        "episode_id": state.episode_id,
        "task_id": "",
        "step": state.step + 1,  # 收尾账同圈中式：圈号 = 已派 task 数 + 1（0928 定稿）
    }
    req = FromHarnessToBrainToolSummarizeReq(
        entries=state.ep_ctx.working_set,
        episode_id=state.episode_id,
        run_id=state.run_id,
        run_goal=state.run_goal,
        episode_goal_id=state.goal.goal_id,
        goal=state.goal.goal,
        # 判据 / 知识 / 背景与该层最后一次判定同源（`review_and_judge` 的 `_request` 组合）：
        # `current_goal(state)` / `current_knowledge(state)` / `state.ep_ctx.background`。
        success_criteria=current_goal(state).success_criteria,
        knowledge="\n\n".join(current_knowledge(state)),
        episode_background=state.ep_ctx.background,
        termination=state.termination,
        judge_reason=state.judge_reason,
        steps=state.step,
        acts_used=state.total_acts,
        max_steps=deps.config.budget.episode_max_tasks,
    )

    # 步骤 1：蒸馏；耗尽时记整条账 + call_exhausted 后上抛。
    try:
        result = deps.summarizer.summarize(req)
    except Exception as exc:
        if isinstance(exc, MaxRetriesExceeded):
            deps.trace.append(
                FromHarnessToTraceToolAppendCallReq(
                    kind=TraceKind.SUMMARIZE_EPISODE_CALL, meta=meta, calls=list(exc.calls)
                )
            )
            deps.trace.append(
                FromHarnessToTraceToolAppendCallExhaustedReq(
                    kind=TraceKind.CALL_EXHAUSTED, meta=meta, link="summarize_episode"
                )
            )
        write_fallback_episode_memory(
            deps,
            run_id=state.run_id,
            run_goal=state.run_goal,
            episode_goal_id=state.goal.goal_id,
            episode_id=state.episode_id,
            goal=state.goal.goal,
            termination=state.termination,
            source="summarize_episode",
            step=state.step + 1,
            cause="summary_retries_exhausted",
            original_error=exc,
        )
        exc._episode_summary_fallback_attempted = True
        raise
    deps.trace.append(
        FromHarnessToTraceToolAppendCallReq(
            kind=TraceKind.SUMMARIZE_EPISODE_CALL, meta=meta, calls=result.calls
        )
    )

    # 步骤 2：落库记账，交出 reason 与记忆。
    written = deps.memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[
                FromHarnessToMemoryToolMemorizeRecord(
                    kind="episode", payload=result.episode_memory.model_dump()
                )
            ]
        )
    )
    stored = result.episode_memory
    deps.trace.append(
        FromHarnessToTraceToolAppendWriteEpisodeReq(
            kind=TraceKind.WRITE_EPISODE_MEMORY, meta=meta, memory=stored
        )
    )
    return {
        "reason": result.summary.reason,
        # `existing` 非空 = 这一局库里已有一条（本次没写进去）：交 None 让父层按 id 补读。
        "memory": None if written.existing else stored,
    }


__all__ = ["summarize_episode"]
