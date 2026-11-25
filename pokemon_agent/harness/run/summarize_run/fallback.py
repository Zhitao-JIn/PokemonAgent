"""Persist a mechanical RunMemory from already stored episode records."""

from __future__ import annotations

from typing import Literal

from pokemon_agent.harness.memory_writes import write_note
from pokemon_agent.prompt import EpisodeFacts, RunFallbackInput, render_text
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendRunFallbackReq,
    FromHarnessToTraceToolAppendWriteRunReq,
)
from pokemon_agent.schemas.harness.domain import EpisodeOutput
from pokemon_agent.schemas.memory import RunMemory
from pokemon_agent.schemas.memory.datastore.task_memory import MemoryIndex

from ..run_state import RunState
from ..runtime import RunRuntime

FallbackCause = Literal["summary_retries_exhausted", "no_material", "graph_error"]


def _build_memory(deps: RunRuntime, state: RunState, episodes: list[EpisodeOutput]) -> RunMemory:
    assert state.termination is not None
    source: Literal["mechanical", "fallback_empty"] = "mechanical" if episodes else "fallback_empty"
    text = render_text(
        deps.prompt_renderer,
        RunFallbackInput(
            kind="run_fallback",
            episodes=[
                EpisodeFacts(
                    episode_id=e.episode_id, termination=e.termination.value, tasks=e.tasks_used
                )
                for e in episodes
            ],
        ),
    )
    summary = text.summary
    return RunMemory(
        run_id=state.run_id,
        campaign_id=state.campaign_id,
        run_goal=state.run_goal.goal,
        episodes=len(episodes),
        succeeded=sum(episode.success for episode in episodes),
        acts_used=sum(episode.acts_used for episode in episodes),
        termination=state.termination.value,
        reason=summary,
        summary_source=source,
        summary=summary,
        markdown=summary,
        quality_score=0,
        quality_rationale=text.quality_rationale,
        pointers=[episode.episode_id for episode in episodes],
        index=MemoryIndex(headline=text.headline, keys=text.keys),
    )


def _trace_fallback(
    deps: RunRuntime,
    state: RunState,
    *,
    episode_count: int,
    source: str,
    cause: FallbackCause,
    result: Literal["success", "existing", "failure"],
    failure_type: str = "",
) -> None:
    deps.trace.append(
        FromHarnessToTraceToolAppendRunFallbackReq(
            kind=TraceKind.RUN_SUMMARY_FALLBACK,
            meta={
                "source": "run_summary_fallback",
                "episode_id": state.run_id,
                "task_id": state.run_id,
                "step": state.step + 1,
            },
            fallback_run_id=state.run_id,
            fallback_episode_count=episode_count,
            fallback_summary_source=source,
            fallback_cause=cause,
            fallback_write_result=result,
            fallback_failure_type=failure_type,
        )
    )


def write_fallback_run_memory(
    deps: RunRuntime,
    state: RunState,
    *,
    cause: FallbackCause,
    original_error: Exception | None = None,
) -> RunMemory:
    """Summarize settled episode outputs and record the memlab write."""
    episodes = [*state.episode_outputs]
    if state.pending_episode is not None:
        episodes.append(state.pending_episode)
    try:
        memory = _build_memory(deps, state, episodes)
        write_error = write_note(
            deps.memlab,
            deps.trace,
            state.campaign_id,
            memory,
            FromHarnessToTraceToolAppendWriteRunReq(
                kind=TraceKind.WRITE_RUN_MEMORY,
                meta={
                    "source": "run.summarize_run",
                    "episode_id": state.run_id,
                    "task_id": state.run_id,
                    "step": state.step + 1,
                },
                memory=memory,
            ),
        )
    except Exception as fallback_error:
        _record_failure(deps, state, episodes, cause, fallback_error)
        if original_error is None:
            raise
        original_error._run_summary_fallback_attempted = True
        original_error.add_note(f"fallback RunMemory write failed: {type(fallback_error).__name__}")
        return _build_memory(deps, state, episodes)
    trace_error: Exception | None = None
    try:
        _trace_fallback(
            deps,
            state,
            episode_count=len(episodes),
            source=memory.summary_source,
            cause=cause,
            result="failure" if write_error else "success",
            failure_type=write_error or "",
        )
    except Exception as error:
        if trace_error is not None:
            trace_error.add_note(f"run fallback outcome trace failed: {type(error).__name__}")
        else:
            trace_error = error
    if trace_error is not None:
        if original_error is None:
            raise trace_error
        original_error.add_note(f"run fallback trace failed: {type(trace_error).__name__}")
    if original_error is not None:
        original_error._run_summary_fallback_attempted = True
    return memory


def _record_failure(
    deps: RunRuntime,
    state: RunState,
    episodes: list[EpisodeOutput],
    cause: FallbackCause,
    failure: Exception,
) -> None:
    try:
        _trace_fallback(
            deps,
            state,
            episode_count=len(episodes),
            source="mechanical" if episodes else "fallback_empty",
            cause=cause,
            result="failure",
            failure_type=type(failure).__name__,
        )
    except Exception as trace_error:
        failure.add_note(f"run fallback failure trace failed: {type(trace_error).__name__}")


__all__ = ["FallbackCause", "write_fallback_run_memory"]
