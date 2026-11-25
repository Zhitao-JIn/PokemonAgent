"""Load prior task background from memlab once."""

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.memory_reads import BackgroundScope, build_situation, retrieve_background

from ..task_runtime import TaskRuntime
from ..task_state import TaskState


def read_task_background(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    context = state.task_ctx
    if context.background_loaded:
        return {}
    deps = runtime.context
    goal = state.goal
    notes = retrieve_background(
        deps.memlab,
        deps.trace,
        level="task",
        scope=BackgroundScope(state.campaign_id, state.run_id, state.episode_id, state.task_id),
        situation=build_situation(
            f"{goal.goal} (success criteria: {goal.success_criteria})",
            state.task_ctx.observation,
            state.task_ctx.ram,
        ),
        max_notes=deps.config.loop.memory_expansion.task.max_expanded,
        meta={
            "source": "retrieve_task_background",
            "episode_id": state.episode_id,
            "task_id": state.task_id,
            "step": state.step + 1,
        },
    )
    return {"task_ctx": context.model_copy(update={"background": notes, "background_loaded": True})}


__all__ = ["read_task_background"]
