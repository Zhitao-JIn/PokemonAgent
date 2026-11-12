"""`read_task_working_set`（task 层）：本 task 的 ActMemory → `task_ctx.working_set`，只装一次。

task 只读**直属下一级**的记忆（本 task 按过的键）：决策、判定、
收尾的标记与蒸馏都取全部。

**为什么只装一次**：这一份的后续增量由写入方直接交出来——`store_step_episode_memory`
落库后把那条 `ActMemory` 并进同一个工作集（`merge_memory`），所以这里不必每圈
再对记忆服务做一次 `index + expand`。守卫是 `working_loaded`：装配期装一次，
之后本单元一律空增量；`read_act_memory` 那条账因此也只在本 task 首圈出现一次。

首圈装到的是空集（本 task 还没有按键），装载位仍然置 `True`——"装过了"回答的是
"还要不要再去问库"，不是"库里有没有"。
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
from pokemon_agent.schemas.memory import ActMemory

from ..task_runtime import TaskRuntime
from ..task_state import TaskState


def read_task_working_set(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    """首圈按 `task_id` 章筛出本 task 的 ActMemory，写 `task_ctx.working_set` 并置位。

    记一条 `read_act_memory`（`refs` 只包含本 task 的条目）；双时刻定案
    （2026-09-27）：检索操作前后取时，进封套做排序与延迟统计的依据。
    后续圈 `working_loaded` 已为 True，返回空增量、不查库、不记账。
    """
    ctx = state.task_ctx
    if ctx.working_loaded:
        return {}
    deps = runtime.context
    ep, task_id = state.episode_id, state.task_id
    t0 = time.time()
    entries = [
        ActMemory.model_validate(item.payload)
        for item in read_working_set(deps.memory, {"task_id": task_id}, run_id=state.run_id)
    ]
    t1 = time.time()
    deps.trace.append(
        FromHarnessToTraceToolAppendRetrieveReq(
            kind=TraceKind.READ_ACT_MEMORY,
            meta={
                "source": "retrieve_act_memories",
                "episode_id": ep,
                "task_id": task_id,
                "step": state.step + 1,
            },
            query=f"task_id={task_id}",
            refs=[f"({m.episode_id}, {m.step})" for m in entries],
            started_at=t0,
            ended_at=t1,
        )
    )
    return {"task_ctx": ctx.model_copy(update={"working_set": entries, "working_loaded": True})}


__all__ = ["read_task_working_set"]
