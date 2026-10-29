"""Load prior same-goal task summaries once per task."""

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.memory_reads import read_background
from pokemon_agent.schemas.memory import TaskMemory

from ..task_runtime import TaskRuntime
from ..task_state import TaskState


def retrieve_task_background(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    if state.task_ctx.task_index_loaded:
        return {}
    assert runtime.context.selector is not None, "task memory selector is not configured"
    memories = [
        TaskMemory.model_validate(item.payload)
        for item in read_background(
            runtime.context.memory,
            runtime.context.selector,
            {"episode_id": state.episode_id},
            keep=lambda row: (
                row.task_goal_id == state.entry_id and row.task_id != state.task.task_id
            ),
            purpose="task.background",
        )
    ]
    memories.sort(key=lambda memory: memory.total_acts)
    index = [
        memory.model_copy(update={"first_frame": None, "last_frame": None}) for memory in memories
    ]
    return {
        "task_ctx": state.task_ctx.model_copy(
            update={"task_index": index, "task_index_loaded": True}
        )
    }
