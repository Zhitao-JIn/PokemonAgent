"""读取本 run 全部局、过往 run 背景；两种读账分别留痕。"""

from __future__ import annotations

import time
from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.memory_reads import (
    build_situation,
    read_background,
    read_working_set,
)
from pokemon_agent.schemas.harness import (
    FromHarnessToTraceToolAppendReq,
    TraceKind,
)
from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory

from ..run_state import PlanContext, RunState
from ..runtime import RunRuntime


def read_plan_context(state: RunState, runtime: Runtime[RunRuntime]) -> dict[str, Any]:
    """写本圈 plan_ctx；详情与背景均全取，不改变读口给出的执行顺序。"""
    working_set = _read_run_working_set(state, runtime)
    background = _read_run_background(state, runtime)
    return {"plan_ctx": PlanContext(working_set=working_set, background=background)}


def _read_run_working_set(state: RunState, runtime: Runtime[RunRuntime]) -> list[EpisodeMemory]:
    """按 run_id 召回全部局详情，记原有读账。"""
    started_at = time.time()
    working_set = [
        EpisodeMemory(**item.payload, markdown=item.content)
        for item in read_working_set(runtime.context.memory, {"run_id": state.run_id})
    ]
    _record_read(
        state,
        runtime,
        TraceKind.READ_EPISODE_MEMORY,
        f"run_id={state.run_id}",
        [memory.episode_id for memory in working_set],
        started_at,
    )
    return working_set


def _read_run_background(state: RunState, runtime: Runtime[RunRuntime]) -> list[RunMemory]:
    """跨目标读取过往 run 的背景，排除本 run，并记录查询与实际保留的 refs。"""
    started_at = time.time()
    assert runtime.context.selector is not None, "run memory selector is not configured"
    memories = [
        RunMemory(**item.payload, markdown=item.content)
        for item in read_background(
            runtime.context.memory,
            runtime.context.selector,
            {"campaign_id": state.campaign_id},
            keep=lambda row: row.run_id != state.run_id,
            purpose="run.background",
            situation=build_situation(state.run_goal.goal, state.observation, state.ram),
            descend=runtime.context.config.loop.memory_expansion == "progressive",
            max_rounds=runtime.context.config.loop.memory_expansion_max_rounds,
            max_ids=runtime.context.config.loop.memory_expansion_max_ids,
            trace=runtime.context.trace,
            trace_meta={
                "source": "run.perceive",
                "episode_id": state.run_id,
                "task_id": state.run_id,
                "step": state.step + 1,
            },
        )
    ]
    _record_read(
        state,
        runtime,
        TraceKind.READ_RUN_MEMORY,
        "runs=all",
        [memory.run_id for memory in memories],
        started_at,
    )
    return memories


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
        FromHarnessToTraceToolAppendReq(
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


__all__ = ["read_plan_context"]
