"""Load prior run background from memlab once."""

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.memory_reads import BackgroundScope, build_situation, retrieve_background

from ..run_state import PlanContext, RunState
from ..runtime import RunRuntime


def read_run_background(state: RunState, runtime: Runtime[RunRuntime]) -> dict[str, Any]:
    context = state.plan_ctx or PlanContext()
    if context.background_loaded:
        return {}
    deps = runtime.context
    goal = state.run_goal
    notes = retrieve_background(
        deps.memlab,
        deps.trace,
        level="run",
        scope=BackgroundScope(state.campaign_id, state.run_id),
        situation=build_situation(
            f"{goal.goal} (success criteria: {goal.success_criteria})", state.observation, state.ram
        ),
        max_notes=deps.config.loop.memory_expansion.run.max_expanded,
        meta={
            "source": "retrieve_run_background",
            "episode_id": state.run_id,
            "task_id": state.run_id,
            "step": state.step + 1,
        },
    )
    return {"plan_ctx": context.model_copy(update={"background": notes, "background_loaded": True})}


__all__ = ["read_run_background"]
