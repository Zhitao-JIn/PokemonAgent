"""Progressive retrieval configuration inherits plan defaults and validates policy."""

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
    }


def test_missing_retrieve_model_inherits_the_complete_plan_link() -> None:
    plan = _link("plan-model", thinking=True)
    models = ModelsConfig.model_validate(
        {
            "text": _link("text-model"),
            "judge": _link("judge-model"),
            "summary": _link("summary-model"),
            "plan": plan,
            "json_mode": True,
        }
    )

    assert models.retrieve.model_dump() == models.plan.model_dump()


def test_loop_accepts_progressive_policy_and_rejects_unknown_policy() -> None:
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
    progressive = LoopConfig.model_validate({**common, "memory_expansion": "progressive"})
    assert (progressive.memory_expansion_max_rounds, progressive.memory_expansion_max_ids) == (2, 2)

    with pytest.raises(ValidationError):
        LoopConfig.model_validate({**common, "memory_expansion": "unknown"})
