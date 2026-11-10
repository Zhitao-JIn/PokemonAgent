"""New memory coordinates are required for every serialized record."""

import pytest
from pydantic import ValidationError

from pokemon_agent.schemas.memory import ActMemory, EpisodeMemory, RunMemory, TaskMemory


def _act() -> ActMemory:
    observation = ActMemory.Observation(step=37, scene="walk")
    return ActMemory(
        before=observation,
        action="up",
        after=observation,
        step=37,
        episode_id="episode-1",
        task_id="task-1",
        task_goal_id="task-goal-1",
        run_id="run-1",
        observations=[],
        outcome=None,
        before_frame=None,
        after_frame=None,
    )


def _task() -> TaskMemory:
    return TaskMemory(
        run_id="run-1",
        episode_id="episode-1",
        task_id="task-1",
        task_goal_id="task-goal-1",
        goal="goal",
        termination="goal_done",
        reason="reason",
        summary_source="llm",
        steps_used=1,
        total_acts=37,
        summary="summary",
        quality_score=0.5,
        quality_rationale="reason",
        facts=[],
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
    )


def _episode() -> EpisodeMemory:
    return EpisodeMemory(
        run_id="run-1",
        run_goal="run goal",
        episode_goal_id="episode-goal-1",
        episode_id="episode-1",
        goal="goal",
        steps=1,
        acts_used=1,
        termination="goal_done",
        reason="reason",
        summary_source="llm",
        summary="summary",
        quality_score=0.5,
        quality_rationale="reason",
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
    )


def _run() -> RunMemory:
    return RunMemory(
        run_id="run-1",
        campaign_id="default",
        run_goal="run goal",
        episodes=1,
        succeeded=1,
        acts_used=1,
        termination="goal_done",
        reason="reason",
        summary_source="llm",
        summary="summary",
        quality_score=0.5,
        quality_rationale="reason",
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
    )


@pytest.mark.parametrize(
    "factory,field",
    [
        (_act, "run_id"),
        (_act, "task_id"),
        (_act, "task_goal_id"),
        (_act, "before.scene"),
        (_act, "after.scene"),
        (_act, "observations"),
        (_act, "outcome"),
        (_task, "task_goal_id"),
        (_task, "termination"),
        (_task, "reason"),
        (_task, "summary_source"),
        (_task, "facts"),
        (_task, "pointers"),
        (_task, "index"),
        (_episode, "run_goal"),
        (_episode, "episode_goal_id"),
        (_episode, "acts_used"),
        (_episode, "termination"),
        (_episode, "reason"),
        (_episode, "summary_source"),
        (_episode, "pointers"),
        (_episode, "index"),
        (_run, "campaign_id"),
        (_run, "acts_used"),
        (_run, "termination"),
        (_run, "reason"),
        (_run, "summary_source"),
        (_run, "pointers"),
        (_run, "index"),
    ],
)
def test_serialized_memory_missing_a_new_field_is_rejected(factory, field: str) -> None:
    record = factory()
    payload = record.model_dump(mode="json")
    if "." in field:
        parent, child = field.split(".")
        payload[parent].pop(child)
    else:
        payload.pop(field)

    with pytest.raises(ValidationError):
        type(record).model_validate(payload)
