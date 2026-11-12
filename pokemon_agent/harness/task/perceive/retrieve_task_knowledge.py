"""`retrieve_task_knowledge`（task 层）：本 task 按**自己的目标 + 当前帧**查一次知识库。

为什么 task 层要自己查：episode 交下来的知识是按**局的目标**检索的，task 的目标
更窄（"去常青市的宝可梦中心"），而知识库里"哪条路通向哪张图"这类事实正是按
task 粒度才匹配得上。query 沿用同一个 `build_knowledge_query`（观测特征 + goal），
只是 goal 换成 task 的——不新造检索词规则，也不给知识库加元数据。

**只在首圈查一次**（`knowledge_loaded`）：知识是静态先验，一圈里不会变；
每圈重查既烧检索时间，也会让账上的 `read_knowledge` 变成"每圈一条"的噪声。
后几圈沿用首圈的结果。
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

from ..task_runtime import TaskRuntime
from ..task_state import TaskState


def retrieve_task_knowledge(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    """查一次领域知识库，写 `task_ctx.knowledge` 并置 `knowledge_loaded`。

    前置条件：`task_ctx.observation` 非空——本单元排在 `close_step` 之后，
    首圈的新帧那时已经转正。
    后置条件：`task_ctx.knowledge` 是命中的知识正文（一篇一条），`knowledge_loaded` 为 True；
    后续圈返回空增量、不查库、不记账。

    记账：`read_knowledge`，`source="retrieve_task_knowledge"`；`refs` 是命中记录的
    `source`（知识文件名）——与 episode 那条同口径，"命中几条"就是 `refs` 的长度。
    """
    ctx = state.task_ctx
    if ctx.knowledge_loaded:
        return {}
    deps = runtime.context
    obs = ctx.observation
    assert obs is not None, "retrieve_task_knowledge 必须排在 close_step 之后（要当前帧）"
    query = build_knowledge_query(obs, state.goal.goal)
    t0 = time.time()
    resp = deps.memory.recall(
        FromHarnessToMemoryToolRecallReq(query=query, limit=deps.config.memory.recall_limit)
    )
    hits = [item for item in resp.items if item.kind == "knowledge"]
    t1 = time.time()
    deps.trace.append(
        FromHarnessToTraceToolAppendRetrieveReq(
            kind=TraceKind.READ_KNOWLEDGE,
            meta={
                "source": "retrieve_task_knowledge",
                "episode_id": state.episode_id,
                "task_id": state.task_id,
                "step": state.step + 1,
            },
            query=query,
            refs=[item.payload.get("source", "") for item in hits],
            started_at=t0,
            ended_at=t1,
        )
    )
    return {
        "task_ctx": ctx.model_copy(
            update={
                "knowledge": [item.content for item in hits],
                "knowledge_loaded": True,
            }
        )
    }


__all__ = ["retrieve_task_knowledge"]
