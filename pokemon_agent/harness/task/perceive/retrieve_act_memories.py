"""Initialize the in-process working set once."""

from typing import Any

from langgraph.runtime import Runtime

from ..task_runtime import TaskRuntime
from ..task_state import TaskState


def read_task_working_set(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    """Mark the existing working set ready for the first child settlement."""
    context = state.task_ctx
    if context.working_loaded:
        return {}
    return {"task_ctx": context.model_copy(update={"working_loaded": True})}


__all__ = ["read_task_working_set"]
