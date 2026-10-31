"""Load prior same-goal task summaries once per task."""

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.memory_reads import build_situation, read_background_with_directory
from pokemon_agent.schemas.memory import TaskMemory

from ..task_runtime import TaskRuntime
from ..task_state import TaskState


def read_task_background(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    if state.task_ctx.background_loaded:
        return {}
    assert runtime.context.selector is not None, "task memory selector is not configured"
    memories, directory = read_background_with_directory(
        runtime.context.memory,
        runtime.context.selector,
        {"episode_id": state.episode_id},
        keep=lambda row: row.task_goal_id == state.goal.goal_id and row.task_id != state.task_id,
        purpose="task.background",
        situation=build_situation(
            f"{state.goal.goal} (success criteria: {state.goal.success_criteria})",
            state.task_ctx.observation,
            state.task_ctx.ram,
        ),
        descend=runtime.context.config.loop.memory_expansion == "progressive",
        max_rounds=runtime.context.config.loop.memory_expansion_max_rounds,
        max_ids=runtime.context.config.loop.memory_expansion_max_ids,
        trace=runtime.context.trace,
        trace_meta={
            "source": "retrieve_task_background",
            "episode_id": state.episode_id,
            "task_id": state.task_id,
            "step": state.step + 1,
        },
    )
    memories = [TaskMemory.model_validate(item.payload) for item in memories]
    memories.sort(key=lambda memory: memory.total_acts)
    index = [
        memory.model_copy(update={"first_frame": None, "last_frame": None}) for memory in memories
    ]
    return {
        "task_ctx": state.task_ctx.model_copy(
            update={
                "background": index,
                "background_directory": directory,
                "background_loaded": True,
            }
        )
    }
