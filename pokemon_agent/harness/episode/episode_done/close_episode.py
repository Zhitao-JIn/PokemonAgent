"""`close_episode`：从终态派生 `EpisodeOutput`，写 `output`，落 `EPISODE_END`。

结算里带上 `state.memory`（本局刚写进库的那条，run 层增量吸收的来源）；
异常摘要 / 空章时它是 None，父层按 id 补读。
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendEpisodeEndReq,
)
from pokemon_agent.schemas.harness.domain import EpisodeOutput

from ..episode_runtime import EpisodeRuntime
from ..episode_state import EpisodeRunState


def close_episode(state: EpisodeRunState, runtime: Runtime[EpisodeRuntime]) -> dict[str, Any]:
    """前置条件：`done` 且 `termination` 非空。"""
    assert state.done and state.termination is not None, "close_episode before the episode finished"
    output = EpisodeOutput(
        episode_id=state.episode_id,
        episode_goal_id=state.goal.goal_id,
        termination=state.termination,
        judge_reason=state.judge_reason,
        reason=state.reason,
        tasks_used=state.step,
        acts_used=state.total_acts,
        observation=state.ep_ctx.observation,
        memory=state.memory,
    )
    runtime.context.trace.append(
        FromHarnessToTraceToolAppendEpisodeEndReq(
            kind=TraceKind.EPISODE_END,
            meta={
                "source": "close_episode",
                "episode_id": state.episode_id,
                "task_id": "",
                "step": state.step + 1,  # 收尾账同圈中式（0928 定稿）
            },
            outcome_episode=output,
        )
    )
    return {"output": output}


__all__ = ["close_episode"]
