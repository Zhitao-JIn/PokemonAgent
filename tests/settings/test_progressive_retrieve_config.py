"""Retrieve and plan use independent required links; loop policy stays validated."""

import pytest
from pydantic import ValidationError

from pokemon_agent.settings.schema.loop import LoopConfig
from pokemon_agent.settings.schema.models import ModelsConfig


def _link(model: str, *, thinking: bool = False) -> dict[str, object]:
    return {
        "model": model,
        "temperature": 0.2,
        "max_tokens": 1234,
        "timeout_s": 17,
        "thinking": thinking,
        "cache_marker": None,
    }


def test_retrieve_link_is_configured_independently_of_plan() -> None:
    plan = _link("plan-model", thinking=True)
    models = ModelsConfig.model_validate(
        {
            "text": _link("text-model"),
            "judge": _link("judge-model"),
            "summary": _link("summary-model"),
            "plan": plan,
            "retrieve": _link("retrieve-model"),
            "json_mode": True,
        }
    )

    assert models.retrieve.model == "retrieve-model"
    assert models.plan.model == "plan-model"


def test_loop_requires_per_layer_expansion_limits_and_rejects_the_old_string() -> None:
    common = {
        "act_stall_limit": 1,
        "episode_stall_limit": 1,
        "run_stall_limit": 1,
        "episode_max_tasks_per_plan": 1,
        "plan_max_new_goals": 1,
        "episode_recursion_limit": 1,
        "run_recursion_limit": 1,
        "eval_freeze_run_plan": False,
        "eval_freeze_episode_plan": False,
    }
    expansion = {
        "task": {"max_rounds": 2, "max_expanded": 3},
        "episode": {"max_rounds": 3, "max_expanded": 4},
        "run": {"max_rounds": 4, "max_expanded": 5},
    }
    configured = LoopConfig.model_validate({**common, "memory_expansion": expansion})
    task = configured.memory_expansion.task
    episode = configured.memory_expansion.episode
    run = configured.memory_expansion.run
    assert (task.max_rounds, task.max_expanded) == (2, 3)
    assert (episode.max_rounds, episode.max_expanded) == (3, 4)
    assert (run.max_rounds, run.max_expanded) == (4, 5)

    with pytest.raises(ValidationError):
        LoopConfig.model_validate({**common, "memory_expansion": "progressive"})
