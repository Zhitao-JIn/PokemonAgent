"""TaskMemory records the provenance of its summary."""

import pytest
from pydantic import ValidationError

from pokemon_agent.schemas.memory import TaskMemory


def task_record() -> dict[str, object]:
    return {
        "run_id": "run-1",
        "episode_id": "episode-1",
        "task_id": "task-1",
        "task_goal_id": "task-goal-1",
        "goal": "reach the door",
        "termination": "error",
        "reason": "A reason.",
        "steps_used": 1,
        "total_acts": 1,
        "summary": "A task summary.",
        "quality_score": 0,
        "quality_rationale": "Mechanical fallback.",
        "facts": [],
        "pointers": [],
        "index": {"headline": "", "keys": [], "evidence": []},
    }


@pytest.mark.parametrize("source", ["llm", "mechanical", "fallback_empty"])
def test_task_memory_accepts_each_summary_source(source: str) -> None:
    record = {**task_record(), "summary_source": source}

    memory = TaskMemory.model_validate(record)

    assert memory.summary_source == source


def test_task_memory_requires_summary_source() -> None:
    with pytest.raises(ValidationError, match="summary_source"):
        TaskMemory.model_validate(task_record())


def test_task_memory_rejects_unknown_summary_source() -> None:
    record = {**task_record(), "summary_source": "unknown"}

    with pytest.raises(ValidationError):
        TaskMemory.model_validate(record)
