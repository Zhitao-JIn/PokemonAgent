"""Load prior episode background from memlab once."""

from typing import Any

from langgraph.runtime import Runtime

from pokemon_agent.harness.memory_reads import BackgroundScope, build_situation, retrieve_background

from ..episode_runtime import EpisodeRuntime
from ..episode_state import EpisodeRunState


def read_episode_background(
    state: EpisodeRunState, runtime: Runtime[EpisodeRuntime]
) -> dict[str, Any]:
    context = state.ep_ctx
    if context.background_loaded:
        return {}
    deps = runtime.context
    goal = state.goal
    notes = retrieve_background(
        deps.memlab,
        deps.trace,
        level="episode",
        scope=BackgroundScope(state.campaign_id, state.run_id, state.episode_id),
        situation=build_situation(
            f"{goal.goal} (success criteria: {goal.success_criteria})",
            state.ep_ctx.observation,
            state.ep_ctx.ram,
        ),
        max_notes=deps.config.loop.memory_expansion.episode.max_expanded,
        meta={
            "source": "retrieve_episode_background",
            "episode_id": state.episode_id,
            "task_id": "",
            "step": state.step + 1,
        },
    )
    return {"ep_ctx": context.model_copy(update={"background": notes, "background_loaded": True})}


__all__ = ["read_episode_background"]
