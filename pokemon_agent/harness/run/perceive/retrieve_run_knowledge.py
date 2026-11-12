"""`retrieve_run_knowledge`：本 run **首圈**按"当前帧 + run 目标"查一次知识库。

只在首圈查一次（`knowledge_loaded`）：知识是静态先验，一圈里不会变；每圈重查既烧
检索时间，也会让账上的 `read_knowledge` 变成"每圈一条"的噪声。后续圈沿用首圈的结果。
"""

from __future__ import annotations

import time
from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.knowledge_query import build_knowledge_query
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolRecallReq,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendRetrieveReq,
)

from ..run_state import RunState
from ..runtime import RunRuntime


def retrieve_run_knowledge(state: RunState, runtime: Runtime[RunRuntime]) -> dict[str, Any]:
    """首圈召回知识并记账，写 `plan_ctx.knowledge` 并置位；后续圈空增量。

    前置条件：observation 与 plan_ctx 非空（上游 `sense` 与装载单元已经起手）。
    后置条件：只更新 `plan_ctx` 的知识那两格。
    """
    assert state.observation is not None, "run knowledge before sense"
    assert state.plan_ctx is not None, "run knowledge before the plan context loaders"
    ctx = state.plan_ctx
    if ctx.knowledge_loaded:
        return {}
    query = build_knowledge_query(state.observation, state.run_goal.goal)
    started_at = time.time()
    response = runtime.context.memory.recall(
        FromHarnessToMemoryToolRecallReq(
            query=query, limit=runtime.context.config.memory.recall_limit
        )
    )
    items = [item for item in response.items if item.kind == "knowledge"]
    ended_at = time.time()
    runtime.context.trace.append(
        FromHarnessToTraceToolAppendRetrieveReq(
            kind=TraceKind.READ_KNOWLEDGE,
            meta={
                "source": "run.retrieve_knowledge",
                "episode_id": state.run_id,
                "task_id": state.run_id,
                "step": state.step + 1,
            },
            query=query,
            refs=[item.payload.get("source", "") for item in items],
            started_at=started_at,
            ended_at=ended_at,
            timings={},
        )
    )
    return {
        "plan_ctx": ctx.model_copy(
            update={"knowledge": [item.content for item in items], "knowledge_loaded": True}
        )
    }
