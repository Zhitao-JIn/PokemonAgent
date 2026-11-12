"""`absorb_episode`：吸收上一圈 `act` 交回的 `EpisodeOutput`——收进 `episode_outputs`、更新失败连击，
外加**那一局刚写进库的 `EpisodeMemory`**。

首圈（`pending_episode` 为 None）不写。与另两层 `absorb_*` 同一个位置：
吸收在 perceive，判定在 review_and_judge。

**记忆从哪来**（spec 4.3）：结算里带着 `memory` 就直接用（`carried`）；没带
（异常收场 / 空章 / `memorize` 报 `existing`）就按 `episode_id` 从库里补读一条
（`store_catchup`）——读不到才算没有增量。

**只并一次**：`guarded(...)` 的 absorb 钩子会先于 perceive 调本函数，紧随其后的
同名单元因为 `pending_episode` 已被清空而直接返回；重复并入由 `merge_memory` 的键断言兜底。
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
from pokemon_agent.schemas.harness.domain import EpisodeOutput, Termination
from pokemon_agent.schemas.memory import EpisodeMemory

from ..run_state import RunState
from ..runtime import RunRuntime


def absorb_episode(state: RunState, runtime: Runtime[RunRuntime]) -> dict[str, Any]:
    """把 `pending_episode` 折进 state、把它的 EpisodeMemory 并进 `plan_ctx.working_set`，并清掉它。

    前置条件：`pending_episode` 非 None 时 `plan_ctx` 非空且 `working_loaded` 为 True
    （首圈 `pending_episode` 为 None，装载与吸收不会在同一圈撞车）。
    后置条件：`pending_episode` 清空；并入成功时 `plan_ctx.working_set` 多一条（到达序）；
    无论并入与否都记一条 `absorb_working_set`（`origin` 说清来源，无增量时 `refs` 为空）。
    """
    out = state.pending_episode
    if out is None:
        return {}
    deps = runtime.context
    assert state.plan_ctx is not None, (
        "absorb_episode 之前 plan_ctx 必须已经起手——首圈 pending_episode 为 None，走不到这里"
    )
    assert state.plan_ctx.working_loaded, (
        "absorb_episode 之前工作集必须已经装好——首圈 pending_episode 为 None，走不到这里"
    )
    t0 = time.time()
    origin, memory = _take_memory(deps, state, out)
    t1 = time.time()

    updates: dict[str, Any] = {
        "episode_outputs": [*state.episode_outputs, out],
        "fail_streak": 0
        if out.success
        else state.fail_streak
        if out.termination in (Termination.BLOCKED, Termination.INTERRUPTED)
        else state.fail_streak + 1,
        "pending_episode": None,
        "total_acts": state.total_acts + out.acts_used,
        "actions_used": state.actions_used + out.acts_used,
    }
    if memory is not None:
        updates["plan_ctx"] = state.plan_ctx.model_copy(
            update={
                "working_set": merge_memory(
                    state.plan_ctx.working_set,
                    memory,
                    key=lambda item: item.episode_id,
                )
            }
        )
    deps.trace.append(
        FromHarnessToTraceToolAppendRetrieveReq(
            kind=TraceKind.ABSORB_WORKING_SET,
            meta={
                "source": "run.absorb_episode",
                "episode_id": state.run_id,
                "task_id": state.run_id,
                "step": state.step + 1,
            },
            query=f"absorb origin={origin}",
            refs=[out.episode_id] if memory is not None else [],
            started_at=t0,
            ended_at=t1,
        )
    )
    return updates


def _take_memory(
    deps: RunRuntime, state: RunState, out: EpisodeOutput
) -> tuple[str, EpisodeMemory | None]:
    """取这一局结算对应的 EpisodeMemory：先看结算带没带，再按 id 补读。"""
    if out.memory is not None:
        return "carried", out.memory
    item = read_child_memory(
        deps.memory,
        {"run_id": state.run_id},
        match=lambda row: row.run_id == state.run_id and row.episode_id == out.episode_id,
    )
    if item is None:
        return "store_catchup", None
    return "store_catchup", EpisodeMemory(**item.payload, markdown=item.content)


__all__ = ["absorb_episode"]
