"""Load a partially expanded tree of prior sibling tasks once per task."""

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.memory_reads import build_situation, read_prior_siblings

from ..task_runtime import TaskRuntime
from ..task_state import TaskState


def read_task_background(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    if state.task_ctx.background_loaded:
        return {}
    assert runtime.context.selector is not None, "task memory selector is not configured"
    limits = runtime.context.config.loop.memory_expansion.task
    background = read_prior_siblings(
        runtime.context.memory,
        runtime.context.selector,
        {"episode_id": state.episode_id},
        keep=lambda row: row.run_id == state.run_id and row.task_id != state.task_id,
        purpose="task.background",
        situation=build_situation(
            f"{state.goal.goal} (success criteria: {state.goal.success_criteria})",
            state.task_ctx.observation,
            state.task_ctx.ram,
        ),
        max_rounds=limits.max_rounds,
        max_expanded=limits.max_expanded,
        trace=runtime.context.trace,
        trace_meta={
            "source": "retrieve_task_background",
            "episode_id": state.episode_id,
            "task_id": state.task_id,
            "step": state.step + 1,
        },
    )
    assert all(
        node.row.run_id == state.run_id
        and node.row.task_id != state.task_id
        and node.row.episode_id == state.episode_id
        for node in background
    ), "task background must contain only prior siblings from this episode"
    return {
        "task_ctx": state.task_ctx.model_copy(
            update={"background": background, "background_loaded": True}
        )
    }
