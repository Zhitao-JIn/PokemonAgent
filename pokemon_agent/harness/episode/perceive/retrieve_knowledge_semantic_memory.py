"""`retrieve_knowledge_semantic_memory`：本局首圈按"当前帧 + 局目标"查一次知识库。

查询沿用 build_knowledge_query，使用当前帧的观测特征与局目标。

**只在首圈查一次**（`knowledge_loaded`），之后整局沿用同一份。"场景变了"与
"上次检索之后有 task 失败"两条自动重查触发已取消（spec D6）：它们让同一段知识
在一局里被反复查、反复记 `read_knowledge`，而局内真正变窄的那部分目标由 task 层
自己的检索（CP2）补——那一层的 query 用的是 task 目标，比局目标更准。
"""

from __future__ import annotations

import time
from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.knowledge_query import build_knowledge_query
from pokemon_agent.schemas.harness import TraceKind
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToMemlabToolKnowledgeSearchReq,
    FromHarnessToTraceToolAppendRetrieveReq,
)

from ..episode_runtime import EpisodeRuntime
from ..episode_state import EpisodeRunState


def retrieve_knowledge_semantic_memory(
    state: EpisodeRunState, runtime: Runtime[EpisodeRuntime]
) -> dict[str, Any]:
    """查一次领域知识库，写 `ep_ctx.knowledge` 并置 `knowledge_loaded`。

    前置条件：`ep_ctx.observation` 非空（本单元排在 `sense` 之后）。
    后置条件：`ep_ctx.knowledge` 是命中的知识正文（一篇一条），`knowledge_loaded` 为 True；
    后续圈返回空增量、不查库、不记账。

    记账使用 read_knowledge，refs 为命中的原子 UUID。
    """
    ctx = state.ep_ctx
    if ctx.knowledge_loaded:
        return {}
    deps = runtime.context
    obs = ctx.observation
    assert obs is not None, "retrieve_knowledge_semantic_memory 必须排在 sense 之后"
    ep, step = state.episode_id, state.step + 1  # 账面步号 = 圈号（0928 定稿）
    query = build_knowledge_query(obs, state.goal.goal)
    t0 = time.time()
    resp = deps.memlab.knowledge_search(
        FromHarnessToMemlabToolKnowledgeSearchReq(
            query=query, limit=deps.config.memory.recall_limit
        )
    )
    t1 = time.time()
    deps.trace.append(
        FromHarnessToTraceToolAppendRetrieveReq(
            kind=TraceKind.READ_KNOWLEDGE,
            meta={
                "source": "retrieve_knowledge_semantic_memory",
                "episode_id": ep,
                "task_id": "",
                "step": step,
            },
            query=query,
            refs=[hit.atom_uuid for hit in resp.hits],
            started_at=t0,
            ended_at=t1,
        )
    )
    return {
        "ep_ctx": ctx.model_copy(
            update={"knowledge": [hit.text for hit in resp.hits], "knowledge_loaded": True}
        )
    }


__all__ = ["build_knowledge_query", "retrieve_knowledge_semantic_memory"]
