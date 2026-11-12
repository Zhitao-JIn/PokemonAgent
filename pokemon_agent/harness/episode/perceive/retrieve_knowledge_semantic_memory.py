"""`retrieve_knowledge_semantic_memory`：本局首圈按"当前帧 + 局目标"查一次知识库。

知识库（BM25 检索）需要一条 query 字符串，而**只按 goal 检索是不够的**：
战斗/菜单类先验（2×2 行动菜单、a 确认 b 取消）在 BM25 里匹配不上——agent 在战斗里
全靠猜，犯过"down×3 当 RUN""用 b 当确认"这类错（knowledge 里都有，就是没被检索到）。
所以 query 拼的是"这一帧观测的特征 + goal"，见 `build_knowledge_query`。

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
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolRecallReq,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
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

    记账：`read_knowledge`，`source="retrieve_knowledge_semantic_memory"`；
    `refs` 列命中记录的 `source`（知识文件名）——"命中几条"就是 `refs` 的长度。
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
    resp = deps.memory.recall(
        FromHarnessToMemoryToolRecallReq(query=query, limit=deps.config.memory.recall_limit)
    )
    hits = [item for item in resp.items if item.kind == "knowledge"]
    t1 = time.time()
    # `refs` 列的是命中记录的 `source`（文件名）——与 task 层那条 `read_knowledge` 同口径。
    # `query` 记**送给 BM25 的那串原文**（不是等值条件，它本来就带空格）。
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
            refs=[item.payload.get("source", "") for item in hits],
            started_at=t0,
            ended_at=t1,
        )
    )
    return {
        "ep_ctx": ctx.model_copy(
            update={"knowledge": [item.content for item in hits], "knowledge_loaded": True}
        )
    }


__all__ = ["build_knowledge_query", "retrieve_knowledge_semantic_memory"]
