"""`absorb_task`：吸收上一圈 `act` 交回的 `TaskOutput`——键数、失败连击、结算列表，
外加**那个 task 刚写进库的 `TaskMemory`**。

**不收帧**：这一圈的当前帧由紧随其后的 `sense` 自己取（完整档）。

**不定案**：盖章、人审、放弃剩余条目都在 `review_and_judge`——那里才知道最终定案
（人可能推翻）。这里的失败连击按机器结算先记，推翻时由 review 修正。

**记忆从哪来**（spec 4.3）：结算里带着 `memory` 就直接用（`carried`）；没带
（异常收场 / 空章 / `memorize` 报 `existing`）就按 `task_id` 从库里补读一条
（`store_catchup`）——读不到才算没有增量，不静默把这一次经历丢掉。

**只并一次**：`guarded(...)` 的 absorb 钩子会先于 perceive 调本函数，紧随其后的
同名单元因为 `pending_task` 已被清空而直接返回；同一次结算不会被并两遍，
重复并入由 `merge_memory` 的键断言兜底。

首圈（`pending_task` 为 None）不写、不记账。
"""

from __future__ import annotations

import time
from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.memory_reads import read_child_memory
from pokemon_agent.harness.working_set import merge_memory
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendRetrieveReq,
)
from pokemon_agent.schemas.harness.domain import TaskOutput, Termination
from pokemon_agent.schemas.memory import TaskMemory

from ..episode_runtime import EpisodeRuntime
from ..episode_state import EpisodeRunState


def absorb_task(state: EpisodeRunState, runtime: Runtime[EpisodeRuntime]) -> dict[str, Any]:
    """把 `pending_task` 折进 state、把它的 TaskMemory 并进 `ep_ctx.working_set`，并清掉它。

    前置条件：`pending_task` 非 None 时 `ep_ctx.working_loaded` 必须为 True
    （首圈 `pending_task` 为 None，装载与吸收不会在同一圈撞车）。
    后置条件：`pending_task` 清空；并入成功时 `ep_ctx.working_set` 多一条且仍按
    `total_acts` 升序；无论并入与否都记一条 `absorb_working_set`（`origin` 说清来源，
    无增量时 `refs` 为空）。
    """
    out = state.pending_task
    if out is None:
        return {}
    deps = runtime.context
    assert state.ep_ctx.working_loaded, (
        "absorb_task 之前工作集必须已经装好——首圈 pending_task 为 None，走不到这里"
    )
    t0 = time.time()
    origin, memory = _take_memory(deps, state, out)
    t1 = time.time()

    updates: dict[str, Any] = {
        "total_acts": state.total_acts + out.steps_used,
        "fail_streak": _fail_streak(state.fail_streak, out),
        "task_outputs": [*state.task_outputs, out],
        "pending_task": None,
    }
    if memory is not None:
        updates["ep_ctx"] = state.ep_ctx.model_copy(
            update={
                "working_set": merge_memory(
                    state.ep_ctx.working_set,
                    memory,
                    key=lambda item: item.task_id,
                    order=lambda item: item.total_acts,
                )
            }
        )
    deps.trace.append(
        FromHarnessToTraceToolAppendRetrieveReq(
            kind=TraceKind.ABSORB_WORKING_SET,
            meta={
                "source": "absorb_task",
                "episode_id": state.episode_id,
                "task_id": "",
                "step": state.step + 1,
            },
            query=f"absorb origin={origin}",
            refs=[f"({state.episode_id}, {out.task_id})"] if memory is not None else [],
            started_at=t0,
            ended_at=t1,
        )
    )
    return updates


def _take_memory(
    deps: EpisodeRuntime, state: EpisodeRunState, out: TaskOutput
) -> tuple[str, TaskMemory | None]:
    """取这一次结算对应的 TaskMemory：先看结算带没带，再按 id 补读。"""
    if out.memory is not None:
        return "carried", out.memory
    item = read_child_memory(
        deps.memory,
        {"episode_id": state.episode_id},
        match=lambda row: row.run_id == state.run_id and row.task_id == out.task_id,
    )
    if item is None:
        return "store_catchup", None
    return "store_catchup", TaskMemory.model_validate(item.payload)


def _fail_streak(streak: int, out: TaskOutput) -> int:
    """成了清零；被打断（`INTERRUPTED`）不算失败、原样保留；其余 +1。"""
    if out.success:
        return 0
    if out.termination in (Termination.INTERRUPTED, Termination.BLOCKED):
        return streak
    return streak + 1


__all__ = ["absorb_task"]
