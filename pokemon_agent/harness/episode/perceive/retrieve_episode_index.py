"""按本 run 和 episode 目标 身份召回其他局索引，不按目标文本匹配。"""

from __future__ import annotations

import time
from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.memory_reads import build_situation, read_background
from pokemon_agent.schemas.harness import (
    FromHarnessToTraceToolAppendReq,
    TraceKind,
)
from pokemon_agent.schemas.memory import EpisodeMemory

from ..episode_runtime import EpisodeRuntime
from ..episode_state import EpisodeRunState


def read_episode_background(
    state: EpisodeRunState, runtime: Runtime[EpisodeRuntime]
) -> dict[str, Any]:
    """返回只更新背景的 ep_ctx，并始终记一条 read_episode_memory。

    调用方保证 run 与 episode 目标 身份已确定；只召回两者均匹配的其他 episode。
    返回的背景不含本局、不跨 run、不按文字相等关联，只供 index_line 渲染。
    """
    deps = runtime.context
    assert state.run_id and state.goal.goal_id, (
        "episode scope requires run and episode 目标 identities"
    )
    ep, step = state.episode_id, state.step + 1
    t0 = time.time()
    assert deps.selector is not None, "episode memory selector is not configured"
    memories = [
        EpisodeMemory(**item.payload, markdown=item.content)
        for item in read_background(
            deps.memory,
            deps.selector,
            {"run_id": state.run_id},
            keep=lambda row: (
                row.episode_goal_id == state.goal.goal_id and row.episode_id != state.episode_id
            ),
            purpose="episode.background",
            situation=build_situation(
                f"{state.goal.goal} (success criteria: {state.goal.success_criteria})",
                state.ep_ctx.observation,
                state.ep_ctx.ram,
            ),
            descend=deps.config.loop.memory_expansion == "progressive",
            max_rounds=deps.config.loop.memory_expansion_max_rounds,
            max_ids=deps.config.loop.memory_expansion_max_ids,
            trace=deps.trace,
            trace_meta={
                "source": "retrieve_episode_index",
                "episode_id": state.episode_id,
                "task_id": "",
                "step": state.step + 1,
            },
        )
    ]
    background = memories
    assert all(
        memory.run_id == state.run_id and memory.episode_goal_id == state.goal.goal_id
        for memory in background
    ), "memory recall violated run and goal equality filters"
    t1 = time.time()
    deps.trace.append(
        FromHarnessToTraceToolAppendReq(
            kind=TraceKind.READ_EPISODE_MEMORY,
            meta={
                "source": "retrieve_episode_index",
                "episode_id": ep,
                "task_id": "",
                "step": step,
            },
            query=f"run_id={state.run_id} episode_goal_id={state.goal.goal_id}",
            refs=[m.episode_id for m in background],
            started_at=t0,
            ended_at=t1,
        )
    )
    return {"ep_ctx": state.ep_ctx.model_copy(update={"background": background})}
