"""EpisodeMemory and RunMemory track where their summaries came from."""

import pytest
from pydantic import ValidationError

from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory


def episode_record() -> dict[str, object]:
    return {
        "episode_id": "episode-1",
        "run_goal": "reach the door",
        "episode_goal_id": "episode-goal-1",
        "run_id": "run-1",
        "goal": "reach the door",
        "steps": 0,
        "acts_used": 0,
        "termination": "goal_done",
        "reason": "A reason.",
        "summary": "A summary.",
        "quality_score": 0,
        "quality_rationale": "Mechanical fallback.",
        "pointers": [],
        "index": {"headline": "", "keys": [], "evidence": []},
    }


def run_record() -> dict[str, object]:
    return {
        "run_id": "run-1",
        "campaign_id": "default",
        "run_goal": "reach the door",
        "episodes": 0,
        "succeeded": 0,
        "acts_used": 0,
        "termination": "goal_done",
        "reason": "A reason.",
        "summary": "A summary.",
        "quality_score": 0,
        "quality_rationale": "Mechanical fallback.",
        "pointers": [],
        "index": {"headline": "", "keys": [], "evidence": []},
    }


@pytest.mark.parametrize("source", ["llm", "mechanical", "fallback_empty"])
def test_episode_memory_accepts_each_summary_source(source: str) -> None:
    memory = EpisodeMemory.model_validate({**episode_record(), "summary_source": source})

    assert memory.summary_source == source


@pytest.mark.parametrize("source", ["llm", "mechanical", "fallback_empty"])
def test_run_memory_accepts_each_summary_source(source: str) -> None:
    memory = RunMemory.model_validate({**run_record(), "summary_source": source})

    assert memory.summary_source == source


def test_episode_and_run_memory_require_summary_source() -> None:
    with pytest.raises(ValidationError, match="summary_source"):
        EpisodeMemory.model_validate(episode_record())
    with pytest.raises(ValidationError, match="summary_source"):
        RunMemory.model_validate(run_record())


@pytest.mark.parametrize(
    "model,record", [(EpisodeMemory, episode_record()), (RunMemory, run_record())]
)
def test_layer_memory_rejects_unknown_summary_source(model, record) -> None:
    with pytest.raises(ValidationError):
        model.model_validate({**record, "summary_source": "unknown"})
