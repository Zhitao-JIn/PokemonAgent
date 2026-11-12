"""run 层工作集与背景树：**两个单元，各只在首圈装一次**（与 task / episode 层同构）。

拆开的理由与另两层相同：这一格的增量是 `plan_ctx` 的不同字段，拆成两个单元之后
守卫各管各的，`working_loaded` / `background_loaded` 与 `knowledge_loaded` 三个位
一一对应；读账（`read_episode_memory` / `read_run_memory`）因此也只在本 run 首圈出现。

`plan_ctx` 为 None 时以 `PlanContext()` 起手——**不再靠"plan_ctx 是否存在"判断装过没有**：
首圈装载单元把它建出来，之后的增量由 `absorb_episode` 直接交出来。

（模块名沿用旧文件名；`read_plan_context` 这个单元已经不存在了，别按旧名找它。）
"""

from __future__ import annotations

import time
from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.memory_reads import (
    build_situation,
    read_prior_siblings,
    read_working_set,
)
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendRetrieveReq,
)
from pokemon_agent.schemas.memory import EpisodeMemory

from ..run_state import PlanContext, RunState
from ..runtime import RunRuntime


def read_run_working_set(state: RunState, runtime: Runtime[RunRuntime]) -> dict[str, Any]:
    """首圈按 `run_id` 召回全部局详情，写 `plan_ctx.working_set` 并置位，记原有读账。

    后续圈 `working_loaded` 已为 True，返回空增量、不查库、不记账。
    """
    ctx = state.plan_ctx if state.plan_ctx is not None else PlanContext()
    if ctx.working_loaded:
        return {}
    started_at = time.time()
    working_set = [
        EpisodeMemory(**item.payload, markdown=item.content)
        for item in read_working_set(
            runtime.context.memory, {"run_id": state.run_id}, run_id=state.run_id
        )
    ]
    _record_read(
        state,
        runtime,
        TraceKind.READ_EPISODE_MEMORY,
        f"run_id={state.run_id}",
        [memory.episode_id for memory in working_set],
        started_at,
    )
    return {"plan_ctx": ctx.model_copy(update={"working_set": working_set, "working_loaded": True})}


def read_run_background(state: RunState, runtime: Runtime[RunRuntime]) -> dict[str, Any]:
    """首圈跨目标读取过往 run 树，`refs` 只记实际展开节点；后续圈空增量。"""
    ctx = state.plan_ctx if state.plan_ctx is not None else PlanContext()
    if ctx.background_loaded:
        return {}
    started_at = time.time()
    assert runtime.context.selector is not None, "run memory selector is not configured"
    limits = runtime.context.config.loop.memory_expansion.run
    background = read_prior_siblings(
        runtime.context.memory,
        runtime.context.selector,
        {"campaign_id": state.campaign_id},
        keep=lambda row: row.run_id != state.run_id,
        purpose="run.background",
        situation=build_situation(state.run_goal.goal, state.observation, state.ram),
        max_rounds=limits.max_rounds,
        max_expanded=limits.max_expanded,
        trace=runtime.context.trace,
        trace_meta={
            "source": "run.perceive",
            "episode_id": state.run_id,
            "task_id": state.run_id,
            "step": state.step + 1,
        },
    )
    assert all(node.row.run_id != state.run_id for node in background)
    _record_read(
        state,
        runtime,
        TraceKind.READ_RUN_MEMORY,
        f"campaign_id={state.campaign_id} exclude_run_id={state.run_id}",
        [node.row.run_id for node in background if node.body is not None],
        started_at,
    )
    return {
        "plan_ctx": ctx.model_copy(update={"background": background, "background_loaded": True})
    }


def _record_read(
    state: RunState,
    runtime: Runtime[RunRuntime],
    kind: TraceKind,
    query: str,
    refs: list[str],
    started_at: float,
) -> None:
    """两本读账共用本格 meta，分别保留各自的查询、refs 与计时。"""
    runtime.context.trace.append(
        FromHarnessToTraceToolAppendRetrieveReq(
            kind=kind,
            meta={
                "source": "run.perceive",
                "episode_id": state.run_id,
                "task_id": state.run_id,
                "step": state.step + 1,
            },
            query=query,
            refs=refs,
            started_at=started_at,
            ended_at=time.time(),
        )
    )


__all__ = ["read_run_background", "read_run_working_set"]
