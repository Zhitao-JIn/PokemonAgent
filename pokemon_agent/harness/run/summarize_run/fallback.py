"""Persist a mechanical RunMemory from already stored episode records."""

from __future__ import annotations

from typing import Literal

from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
    FromHarnessToMemoryToolMemorizeResp,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendRunFallbackReq,
    FromHarnessToTraceToolAppendWriteRunReq,
)
from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory
from pokemon_agent.schemas.memory.datastore.task_memory import MemoryIndex

from ..run_state import RunState
from ..runtime import RunRuntime

FallbackCause = Literal["summary_retries_exhausted", "no_material", "graph_error"]


def _read_episodes(deps: RunRuntime, run_id: str) -> list[EpisodeMemory]:
    rows = deps.memory.index(FromHarnessToMemoryToolIndexReq(scope={"run_id": run_id})).rows
    ids = [row.id for row in rows if row.kind == "episode"]
    items = deps.memory.expand(FromHarnessToMemoryToolExpandReq(ids=ids)).items
    episodes = [
        EpisodeMemory.model_validate({**item.payload, "markdown": item.content})
        for item in items
        if item.kind == "episode"
    ]
    return episodes


def _build_memory(state: RunState, episodes: list[EpisodeMemory]) -> RunMemory:
    assert state.termination is not None
    source: Literal["mechanical", "fallback_empty"] = "mechanical" if episodes else "fallback_empty"
    details = "; ".join(
        f"{episode.episode_id}:停止类别={episode.termination},task数={episode.steps}"
        for episode in episodes
    )
    summary = f"摘要生成失败；episode 数：{len(episodes)}"
    if details:
        summary += f"；各 episode：{details}"
    else:
        summary += "；无可蒸素材"
    keys = ["摘要失败", f"episodes{len(episodes)}"[:12]]
    if episodes:
        keys.append(f"停止{episodes[-1].termination}"[:12])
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
        quality_rationale="摘要生成失败；仅按已落盘 episode 记录机械汇总。",
        pointers=[episode.episode_id for episode in episodes],
        index=MemoryIndex(
            headline=f"摘要生成失败：run 机械汇总 {len(episodes)} 个 episode", keys=keys[:5]
        ),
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
    """Read persisted episodes, write an idempotent mechanical run memory, and trace outcome."""
    episodes: list[EpisodeMemory] = []
    try:
        episodes = _read_episodes(deps, state.run_id)
        memory = _build_memory(state, episodes)
        result = _memorize(deps, memory)
    except Exception as fallback_error:
        _record_failure(deps, state, episodes, cause, fallback_error)
        if original_error is None:
            raise
        original_error._run_summary_fallback_attempted = True
        original_error.add_note(f"fallback RunMemory write failed: {type(fallback_error).__name__}")
        return _build_memory(state, episodes)
    trace_error: Exception | None = None
    try:
        _record_write(deps, state, memory, bool(result.stored))
    except Exception as error:
        trace_error = error
    try:
        _trace_fallback(
            deps,
            state,
            episode_count=len(episodes),
            source=memory.summary_source,
            cause=cause,
            result="existing" if result.existing else "success",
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


def _memorize(deps: RunRuntime, memory: RunMemory) -> FromHarnessToMemoryToolMemorizeResp:
    return deps.memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[
                FromHarnessToMemoryToolMemorizeRecord(
                    kind="run", payload=memory.model_dump(mode="json")
                )
            ]
        )
    )


def _record_write(deps: RunRuntime, state: RunState, memory: RunMemory, stored: bool) -> None:
    if stored:
        deps.trace.append(
            FromHarnessToTraceToolAppendWriteRunReq(
                kind=TraceKind.WRITE_RUN_MEMORY,
                meta={
                    "source": "run.summarize_run",
                    "episode_id": state.run_id,
                    "task_id": state.run_id,
                    "step": state.step + 1,
                },
                memory=memory,
            )
        )


def _record_failure(
    deps: RunRuntime,
    state: RunState,
    episodes: list[EpisodeMemory],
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
