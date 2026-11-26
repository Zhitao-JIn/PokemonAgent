"""Initialize the in-process working set once."""

from typing import Any

from langgraph.runtime import Runtime

from ..run_state import PlanContext, RunState
from ..runtime import RunRuntime


def read_run_working_set(state: RunState, runtime: Runtime[RunRuntime]) -> dict[str, Any]:
    """Mark the existing working set ready for the first child settlement."""
    context = state.plan_ctx or PlanContext()
    if context.working_loaded:
        return {}
    return {"plan_ctx": context.model_copy(update={"working_loaded": True})}


__all__ = ["read_run_working_set"]
