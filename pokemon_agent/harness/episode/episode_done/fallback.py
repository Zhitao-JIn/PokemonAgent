"""Persist a mechanical EpisodeMemory when model distillation cannot finish."""

from __future__ import annotations

from typing import Literal

from pokemon_agent.prompt import EpisodeFallbackInput, TaskFacts, render_text
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
    FromHarnessToMemoryToolMemorizeResp,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendEpisodeFallbackReq,
    FromHarnessToTraceToolAppendWriteEpisodeReq,
)
from pokemon_agent.schemas.harness.domain import Termination
from pokemon_agent.schemas.memory import EpisodeMemory, TaskMemory
from pokemon_agent.schemas.memory.datastore.task_memory import MemoryIndex

from ..episode_runtime import EpisodeRuntime

FallbackCause = Literal["summary_retries_exhausted", "no_material", "graph_error"]


def read_episode_tasks(deps: EpisodeRuntime, run_id: str, episode_id: str) -> list[TaskMemory]:
    rows = deps.memory.index(FromHarnessToMemoryToolIndexReq(scope={"episode_id": episode_id})).rows
    ids = [row.id for row in rows if row.run_id == run_id and row.kind == "task"]
    items = deps.memory.expand(FromHarnessToMemoryToolExpandReq(ids=ids)).items
    tasks = [TaskMemory.model_validate(item.payload) for item in items if item.kind == "task"]
    return sorted(tasks, key=lambda task: (task.total_acts, task.task_id))


def _build_memory(
    *,
    deps: EpisodeRuntime,
    run_id: str,
    run_goal: str,
    episode_goal_id: str,
    episode_id: str,
    goal: str,
    termination: Termination,
    tasks: list[TaskMemory],
) -> EpisodeMemory:
    source: Literal["mechanical", "fallback_empty"] = "mechanical" if tasks else "fallback_empty"
    task_count = len(tasks)
    act_count = sum(task.steps_used for task in tasks)
    text = render_text(
        deps.prompt_renderer,
        EpisodeFallbackInput(
            kind="episode_fallback",
            termination=termination.value,
            act_count=act_count,
            tasks=[
                TaskFacts(task_id=t.task_id, termination=t.termination, steps=t.steps_used)
                for t in tasks
            ],
        ),
    )
    summary = text.summary
    return EpisodeMemory(
        episode_id=episode_id,
        run_id=run_id,
        run_goal=run_goal,
        episode_goal_id=episode_goal_id,
        goal=goal,
        steps=task_count,
        acts_used=act_count,
        termination=termination.value,
        reason=summary,
        summary_source=source,
        summary=summary,
        markdown=summary,
        quality_score=0,
        quality_rationale=text.quality_rationale,
        pointers=[task.task_id for task in tasks],
        index=MemoryIndex(headline=text.headline, keys=text.keys),
    )


def _trace(
    deps: EpisodeRuntime,
    *,
    episode_id: str,
    task_count: int,
    source: str,
    cause: FallbackCause,
    result: Literal["success", "existing", "failure"],
    source_name: str,
    step: int,
    failure_type: str = "",
) -> None:
    deps.trace.append(
        FromHarnessToTraceToolAppendEpisodeFallbackReq(
            kind=TraceKind.EPISODE_SUMMARY_FALLBACK,
            meta={"source": source_name, "episode_id": episode_id, "task_id": "", "step": step},
            fallback_episode_id=episode_id,
            fallback_task_count=task_count,
            fallback_summary_source=source,
            fallback_cause=cause,
            fallback_write_result=result,
            fallback_failure_type=failure_type,
        )
    )


def write_fallback_episode_memory(
    deps: EpisodeRuntime,
    *,
    run_id: str,
    run_goal: str,
    episode_goal_id: str,
    episode_id: str,
    goal: str,
    termination: Termination,
    source: str,
    step: int,
    cause: FallbackCause,
    original_error: Exception | None = None,
) -> EpisodeMemory:
    """Read persisted task records and write an idempotent mechanical episode memory."""
    tasks: list[TaskMemory] = []
    try:
        tasks = read_episode_tasks(deps, run_id, episode_id)
        memory = _build_memory(
            deps=deps,
            run_id=run_id,
            run_goal=run_goal,
            episode_goal_id=episode_goal_id,
            episode_id=episode_id,
            goal=goal,
            termination=termination,
            tasks=tasks,
        )
        result = _memorize(deps, memory)
    except Exception as fallback_error:
        _record_failure(deps, episode_id, len(tasks), tasks, cause, source, step, fallback_error)
        if original_error is None:
            raise
        original_error.add_note(
            f"fallback EpisodeMemory write failed: {type(fallback_error).__name__}"
        )
        return _build_memory(
            deps=deps,
            run_id=run_id,
            run_goal=run_goal,
            episode_goal_id=episode_goal_id,
            episode_id=episode_id,
            goal=goal,
            termination=termination,
            tasks=tasks,
        )
    trace_error: Exception | None = None
    try:
        _record_write(deps, memory, source, step, bool(result.stored))
    except Exception as error:
        trace_error = error
    try:
        _trace(
            deps,
            episode_id=episode_id,
            task_count=len(tasks),
            source=memory.summary_source,
            cause=cause,
            result="existing" if result.existing else "success",
            source_name=source,
            step=step,
        )
    except Exception as error:
        if trace_error is not None:
            trace_error.add_note(f"episode fallback outcome trace failed: {type(error).__name__}")
        else:
            trace_error = error
    if trace_error is not None:
        if original_error is None:
            raise trace_error
        original_error.add_note(f"episode fallback trace failed: {type(trace_error).__name__}")
    return memory


def _memorize(deps: EpisodeRuntime, memory: EpisodeMemory) -> FromHarnessToMemoryToolMemorizeResp:
    return deps.memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[
                FromHarnessToMemoryToolMemorizeRecord(
                    kind="episode", payload=memory.model_dump(mode="json")
                )
            ]
        )
    )


def _record_write(
    deps: EpisodeRuntime, memory: EpisodeMemory, source: str, step: int, stored: bool
) -> None:
    if stored:
        deps.trace.append(
            FromHarnessToTraceToolAppendWriteEpisodeReq(
                kind=TraceKind.WRITE_EPISODE_MEMORY,
                meta={
                    "source": source,
                    "episode_id": memory.episode_id,
                    "task_id": "",
                    "step": step,
                },
                memory=memory,
            )
        )


def _record_failure(
    deps: EpisodeRuntime,
    episode_id: str,
    task_count: int,
    tasks: list[TaskMemory],
    cause: FallbackCause,
    source_name: str,
    step: int,
    failure: Exception,
) -> None:
    try:
        _trace(
            deps,
            episode_id=episode_id,
            task_count=task_count,
            source="mechanical" if tasks else "fallback_empty",
            cause=cause,
            result="failure",
            source_name=source_name,
            step=step,
            failure_type=type(failure).__name__,
        )
    except Exception as trace_error:
        failure.add_note(f"episode fallback failure trace failed: {type(trace_error).__name__}")


__all__ = ["FallbackCause", "read_episode_tasks", "write_fallback_episode_memory"]
