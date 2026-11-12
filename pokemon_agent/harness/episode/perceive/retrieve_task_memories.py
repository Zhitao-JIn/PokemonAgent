"""`read_episode_working_set`（episode 层）：本局的 TaskMemory → `ep_ctx.working_set`，只装一次。

episode 只读**直属下一级**的记忆：判定、拆解、收尾的蒸馏都用这一份（按 `total_acts` 升序）。
不读 ActMemory——按键层的细节由 task 层自己消化进 TaskMemory。

**为什么只装一次**：这一份的后续增量由写入方直接交出来——`absorb_task` 把刚结算的
`TaskMemory` 并进同一个工作集（`merge_memory`），所以这里不必每圈再对记忆服务做一次
`index + expand`。守卫是 `working_loaded`：装配期装一次，之后本单元一律空增量；
`read_task_memory` 那条账因此也只在本局首圈出现一次。
"""

from __future__ import annotations

import time
from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.memory_reads import read_working_set
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendRetrieveReq,
)
from pokemon_agent.schemas.memory import TaskMemory

from ..episode_runtime import EpisodeRuntime
from ..episode_state import EpisodeRunState


def read_episode_working_set(
    state: EpisodeRunState, runtime: Runtime[EpisodeRuntime]
) -> dict[str, Any]:
    """首圈查本局全部 TaskMemory，写 episode 工作集并置位，记一条 `read_task_memory`。

    后续圈 `working_loaded` 已为 True，返回空增量、不查库、不记账。
    """
    ctx = state.ep_ctx
    if ctx.working_loaded:
        return {}
    deps = runtime.context
    ep, step = state.episode_id, state.step + 1  # 账面步号 = 圈号（0928 定稿）
    t0 = time.time()
    memories = [
        TaskMemory.model_validate(item.payload)
        for item in read_working_set(deps.memory, {"episode_id": ep}, run_id=state.run_id)
    ]
    t1 = time.time()
    deps.trace.append(
        FromHarnessToTraceToolAppendRetrieveReq(
            kind=TraceKind.READ_TASK_MEMORY,
            meta={
                "source": "retrieve_task_memories",
                "episode_id": ep,
                "task_id": "",
                "step": step,
            },
            query=f"episode_id={ep}",
            refs=[f"({m.episode_id}, {m.task_id})" for m in memories],
            started_at=t0,
            ended_at=t1,
        )
    )
    return {"ep_ctx": ctx.model_copy(update={"working_set": memories, "working_loaded": True})}


__all__ = ["read_episode_working_set"]
