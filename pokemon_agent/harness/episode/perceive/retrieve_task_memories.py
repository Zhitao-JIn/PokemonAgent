"""Initialize the in-process working set once."""

from typing import Any

from langgraph.runtime import Runtime

from ..episode_runtime import EpisodeRuntime
from ..episode_state import EpisodeRunState


def read_episode_working_set(
    state: EpisodeRunState, runtime: Runtime[EpisodeRuntime]
) -> dict[str, Any]:
    """Mark the existing working set ready for the first child settlement."""
    context = state.ep_ctx
    if context.working_loaded:
        return {}
    return {"ep_ctx": context.model_copy(update={"working_loaded": True})}


__all__ = ["read_episode_working_set"]
