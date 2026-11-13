"""Build and persist a mechanical TaskMemory when model summarization cannot finish."""

from __future__ import annotations

from typing import Literal

from pokemon_agent.memory.facts import task_step_range
from pokemon_agent.prompt import TaskFallbackInput, render_text
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendTaskFallbackReq,
)
from pokemon_agent.schemas.harness.domain import TaskInput
from pokemon_agent.schemas.memory import ActMemory, TaskMemory
from pokemon_agent.schemas.memory.datastore.fact import Fact
from pokemon_agent.schemas.memory.datastore.task_memory import MemoryIndex

from ..task_runtime import TaskRuntime

FallbackCause = Literal["summary_retries_exhausted", "graph_error"]


def read_task_acts(deps: TaskRuntime, run_id: str, task_id: str) -> list[ActMemory]:
    rows = deps.memory.index(FromHarnessToMemoryToolIndexReq(scope={"task_id": task_id})).rows
    ids = [row.id for row in rows if row.run_id == run_id and row.kind == "act"]
    expanded = deps.memory.expand(FromHarnessToMemoryToolExpandReq(ids=ids)).items
    acts = [ActMemory.model_validate(item.payload) for item in expanded if item.kind == "act"]
    return sorted(acts, key=lambda item: item.after.step)


def _mechanical_memory(
    deps: TaskRuntime, task_input: TaskInput, acts: list[ActMemory], cause: FallbackCause
) -> TaskMemory:
    source: Literal["mechanical", "fallback_empty"] = "mechanical" if acts else "fallback_empty"
    scene = acts[-1].after.scene if acts else ""
    count = len(acts)
    text = render_text(
        deps.prompt_renderer,
        TaskFallbackInput(kind="task_fallback", act_count=count, cause=cause, scene=scene),
    )
    summary = text.summary
    facts = [
        Fact(
            step=acts[-1].after.step if acts else task_input.total_acts,
            sub=0,
            kind="mechanical_summary_failure",
            place=None,
            object=None,
            text=text.fact_text,
            task_id=task_input.task_id,
            episode_id=task_input.episode_id,
        )
    ]
    if scene and acts:
        facts.append(
            Fact(
                step=acts[-1].after.step,
                sub=0,
                kind="last_visible_scene",
                place=None,
                object=None,
                text=scene,
                task_id=task_input.task_id,
                episode_id=task_input.episode_id,
            )
        )
    return TaskMemory(
        run_id=task_input.run_id,
        episode_id=task_input.episode_id,
        task_goal_id=task_input.goal.goal_id,
        task_id=task_input.task_id,
        goal=task_input.goal.goal,
        termination="error",
        reason=summary,
        summary_source=source,
        steps_used=count,
        total_acts=acts[0].before.step if acts else task_input.total_acts,
        summary=summary,
        quality_score=0,
        quality_rationale=text.quality_rationale,
        facts=facts,
        pointers=task_step_range(acts),
        index=MemoryIndex(headline=text.headline, keys=text.keys, evidence=[]),
    )


def _fallback_trace(
    deps: TaskRuntime,
    task_input: TaskInput,
    *,
    act_count: int,
    source: str,
    cause: FallbackCause,
    result: Literal["success", "failure"],
    failure_type: str = "",
) -> None:
    deps.trace.append(
        FromHarnessToTraceToolAppendTaskFallbackReq(
            kind=TraceKind.TASK_SUMMARY_FALLBACK,
            meta={
                "source": "task_summary_fallback",
                "episode_id": task_input.episode_id,
                "task_id": task_input.task_id,
                "step": act_count + 1,
            },
            fallback_act_count=act_count,
            fallback_summary_source=source,
            fallback_cause=cause,
            fallback_write_result=result,
            fallback_failure_type=failure_type,
        )
    )


def write_fallback_task_memory(
    deps: TaskRuntime,
    task_input: TaskInput,
    *,
    cause: FallbackCause,
    original_error: Exception,
) -> None:
    """Read persisted acts, write a mechanical record, and preserve the original error."""
    acts: list[ActMemory] = []
    try:
        acts = read_task_acts(deps, task_input.run_id, task_input.task_id)
        memory = _mechanical_memory(deps, task_input, acts, cause)
        deps.memory.memorize(
            FromHarnessToMemoryToolMemorizeReq(
                records=[
                    FromHarnessToMemoryToolMemorizeRecord(
                        kind="task", payload=memory.model_dump(mode="json")
                    )
                ]
            )
        )
    except Exception as fallback_error:
        original_error._task_summary_fallback_attempted = True
        try:
            _fallback_trace(
                deps,
                task_input,
                act_count=len(acts),
                source="mechanical" if acts else "fallback_empty",
                cause=cause,
                result="failure",
                failure_type=type(fallback_error).__name__,
            )
        except Exception as trace_error:
            original_error.add_note(f"fallback trace failed: {type(trace_error).__name__}")
        original_error.add_note(
            f"fallback TaskMemory write failed: {type(fallback_error).__name__}"
        )
        return

    original_error._task_summary_fallback_attempted = True
    try:
        _fallback_trace(
            deps,
            task_input,
            act_count=len(acts),
            source=memory.summary_source,
            cause=cause,
            result="success",
        )
    except Exception as trace_error:
        original_error.add_note(f"fallback success trace failed: {type(trace_error).__name__}")


__all__ = ["read_task_acts", "write_fallback_task_memory"]
