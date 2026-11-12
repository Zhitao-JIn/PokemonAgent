"""按本 run 召回其他 episode 的部分展开树，不按目标身份过滤。"""

from __future__ import annotations

import time
from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.memory_reads import build_situation, read_prior_siblings
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendRetrieveReq,
)

from ..episode_runtime import EpisodeRuntime
from ..episode_state import EpisodeRunState


def read_episode_background(
    state: EpisodeRunState, runtime: Runtime[EpisodeRuntime]
) -> dict[str, Any]:
    """首圈返回同 run 的先前兄弟树，并用实际展开节点记录读账 refs；后续圈空增量。"""
    ctx = state.ep_ctx
    if ctx.background_loaded:
        return {}
    deps = runtime.context
    assert state.run_id and state.goal.goal_id, (
        "episode scope requires run and episode 目标 identities"
    )
    ep, step = state.episode_id, state.step + 1
    t0 = time.time()
    assert deps.selector is not None, "episode memory selector is not configured"
    limits = deps.config.loop.memory_expansion.episode
    background = read_prior_siblings(
        deps.memory,
        deps.selector,
        {"run_id": state.run_id},
        keep=lambda row: row.run_id == state.run_id and row.episode_id != state.episode_id,
        purpose="episode.background",
        situation=build_situation(
            f"{state.goal.goal} (success criteria: {state.goal.success_criteria})",
            state.ep_ctx.observation,
            state.ep_ctx.ram,
        ),
        max_rounds=limits.max_rounds,
        max_expanded=limits.max_expanded,
        trace=deps.trace,
        trace_meta={
            "source": "retrieve_episode_index",
            "episode_id": state.episode_id,
            "task_id": "",
            "step": state.step + 1,
        },
    )
    assert all(
        node.row.run_id == state.run_id and node.row.episode_id != state.episode_id
        for node in background
    ), "memory recall violated the sibling episode scope"
    deps.trace.append(
        FromHarnessToTraceToolAppendRetrieveReq(
            kind=TraceKind.READ_EPISODE_MEMORY,
            meta={
                "source": "retrieve_episode_index",
                "episode_id": ep,
                "task_id": "",
                "step": step,
            },
            query=f"run_id={state.run_id} exclude_episode_id={state.episode_id}",
            refs=[node.row.episode_id for node in background if node.body is not None],
            started_at=t0,
            ended_at=time.time(),
        )
    )
    return {"ep_ctx": ctx.model_copy(update={"background": background, "background_loaded": True})}
