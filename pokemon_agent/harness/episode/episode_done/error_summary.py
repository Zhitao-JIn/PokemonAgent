"""Summarize an Episode AgentError before returning its ERROR outcome."""

from __future__ import annotations

import logging
from types import SimpleNamespace

from pokemon_agent.errors import AgentError
from pokemon_agent.prompt import ErrorReasonInput, render_text
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendLifecycleErrorReq,
)
from pokemon_agent.schemas.harness.domain import EpisodeInput, EpisodeOutput, Termination
from pokemon_agent.schemas.memory import TaskMemory

from ..episode_runtime import EpisodeRuntime
from ..episode_state import EpisodeRunState
from .fallback import read_episode_tasks, write_fallback_episode_memory
from .summarize_episode import summarize_episode


def settle_episode_error(
    deps: EpisodeRuntime,
    episode_input: EpisodeInput,
    state: EpisodeRunState,
    exc: AgentError,
) -> EpisodeOutput:
    """Try an LLM error summary, mechanically fall back, and return an ERROR outcome."""
    tasks = read_episode_tasks(deps, episode_input.run_id, episode_input.episode_id)
    reason = render_text(
        deps.prompt_renderer, ErrorReasonInput(kind="error_reason", context="episode")
    ).reason
    error_state = _error_state(state, tasks, reason)
    if tasks:
        try:
            reason = str(summarize_episode(error_state, SimpleNamespace(context=deps))["reason"])
        except Exception as summary_error:
            logging.getLogger(__name__).exception("error episode summary failed")
            reason = render_text(
                deps.prompt_renderer, ErrorReasonInput(kind="error_reason", context="summary")
            ).reason
            if not getattr(summary_error, "_episode_summary_fallback_attempted", False):
                _write_fallback(deps, episode_input, error_state, summary_error)
    else:
        _write_fallback(deps, episode_input, error_state, exc)
    _record_error(deps, episode_input, state, exc)
    return EpisodeOutput(
        episode_id=episode_input.episode_id,
        episode_goal_id=episode_input.goal.goal_id,
        termination=Termination.ERROR,
        judge_reason=error_state.judge_reason,
        reason=reason,
        tasks_used=len(tasks),
        acts_used=sum(task.steps_used for task in tasks),
    )


def _error_state(state: EpisodeRunState, tasks: list[TaskMemory], reason: str) -> EpisodeRunState:
    """Rebuild the abnormal-summary input from persisted TaskMemory records."""
    return state.model_copy(
        update={
            "step": len(tasks),
            "total_acts": sum(task.steps_used for task in tasks),
            "ep_ctx": state.ep_ctx.model_copy(update={"working_set": tasks}),
            "termination": Termination.ERROR,
            "judge_reason": reason,
        }
    )


def _write_fallback(
    deps: EpisodeRuntime,
    episode_input: EpisodeInput,
    state: EpisodeRunState,
    exc: Exception,
) -> None:
    """Persist a mechanical EpisodeMemory for the abnormal outcome."""
    write_fallback_episode_memory(
        deps,
        run_id=episode_input.run_id,
        run_goal=episode_input.run_goal,
        episode_goal_id=episode_input.goal.goal_id,
        episode_id=episode_input.episode_id,
        goal=episode_input.goal.goal,
        termination=Termination.ERROR,
        source="episode_entry.settle_error",
        step=state.step + 1,
        cause="summary_retries_exhausted" if state.ep_ctx.working_set else "graph_error",
        original_error=exc,
    )


def _record_error(
    deps: EpisodeRuntime, episode_input: EpisodeInput, state: EpisodeRunState, exc: AgentError
) -> None:
    """Record the episode exception after its summary path has settled."""
    deps.trace.append(
        FromHarnessToTraceToolAppendLifecycleErrorReq(
            kind=TraceKind.EPISODE_ERROR,
            meta={
                "source": "episode_entry.settle_error",
                "episode_id": episode_input.episode_id,
                "task_id": "",
                "step": state.step + 1,
            },
            error=f"{type(exc).__name__}: {exc}",
        )
    )


__all__ = ["settle_episode_error"]
