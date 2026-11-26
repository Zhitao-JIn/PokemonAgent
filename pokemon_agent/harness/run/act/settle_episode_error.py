"""`settle_episode_error`：整局抛错时的收场——补空章、记 `episode_error`、兜成 `ERROR` 结算。"""

from __future__ import annotations

from pokemon_agent.errors import AgentError
from pokemon_agent.prompt import ErrorReasonInput, render_text
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendLifecycleErrorReq,
)
from pokemon_agent.schemas.harness.domain import EpisodeInput, EpisodeOutput, Termination

from ...episode import episode_entry
from ...episode.episode_done.fallback import write_fallback_episode_memory
from ...episode.episode_runtime import EpisodeRuntime


def settle_episode_error(
    deps: EpisodeRuntime, run_id: str, episode_input: EpisodeInput, exc: Exception, *, source: str
) -> EpisodeOutput:
    """补空章 → 记 `episode_error`；`AgentError` 兜成 `ERROR` 结算，别的原样上抛。

    补空章保证"一局恰好一条 EpisodeMemory"：episode 图已经死了，只能由接住它的人代写。
    source：接住异常的位置（`"run.act"`），
        记进空章与 `episode_error` 的 `source`。
    """
    episode_id = episode_input.episode_id
    reason = render_text(
        deps.prompt_renderer, ErrorReasonInput(kind="error_reason", context="episode")
    ).reason
    memory = getattr(
        exc, "_episode_summary_fallback_memory", None
    ) or write_fallback_episode_memory(
        deps,
        campaign_id=episode_input.campaign_id,
        run_id=run_id,
        run_goal=episode_input.run_goal,
        episode_goal_id=episode_input.goal.goal_id,
        episode_id=episode_id,
        goal=episode_input.goal.goal,
        termination=Termination.ERROR,
        source=source,
        step=0,
        cause="graph_error",
        tasks=[],
        original_error=exc,
    )
    deps.trace.append(
        FromHarnessToTraceToolAppendLifecycleErrorReq(
            kind=TraceKind.EPISODE_ERROR,
            meta={"source": source, "episode_id": episode_id, "task_id": "", "step": 0},
            error=episode_entry.exc_snapshot(exc),
        )
    )
    if not isinstance(exc, AgentError):
        raise exc
    return EpisodeOutput(
        episode_id=episode_id,
        episode_goal_id=episode_input.goal.goal_id,
        termination=Termination.ERROR,
        judge_reason=reason,
        reason=reason,
        tasks_used=0,
        acts_used=0,
        memory=memory,
    )


__all__ = ["settle_episode_error"]
