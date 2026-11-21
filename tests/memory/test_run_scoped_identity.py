"""Run identity scopes duplicate detection, monotonic steps, and derived child counts."""

from pathlib import Path

import pytest
from _doubles.memory import DeterministicEmbedder, OverlapReranker

from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.schemas.memory import ActMemory, EpisodeMemory, TaskMemory
from tests._doubles.meilisearch_server import fake_knowledge_store


def _capability(root: Path) -> MemoryCapability:
    return MemoryCapability(
        DeterministicEmbedder(),
        OverlapReranker(),
        memory_root=root,
        knowledge_store=fake_knowledge_store(root),
        fuse_multiplier=3,
        fuse_floor=10,
    )


def _episode(run_id: str) -> EpisodeMemory:
    return EpisodeMemory(
        run_id=run_id,
        episode_id="e1",
        run_goal="finish the gym",
        episode_goal_id="g1",
        goal="reach the door",
        steps=1,
        acts_used=1,
        termination="goal_done",
        reason="arrived",
        summary="Reached the door.",
        markdown="Reached the door.",
        quality_score=0.5,
        quality_rationale="clear outcome",
        pointers=[],
        index={"headline": "door", "keys": [], "evidence": []},
        summary_source="llm",
    )


def _task(run_id: str) -> TaskMemory:
    return TaskMemory(
        run_id=run_id,
        episode_id="e1",
        task_id="t1",
        task_goal_id="g1",
        goal="reach the door",
        termination="goal_done",
        reason="arrived",
        summary_source="llm",
        steps_used=1,
        total_acts=1,
        summary="Reached the door.",
        quality_score=0.5,
        quality_rationale="clear outcome",
        facts=[],
        pointers=[],
        index={"headline": "door", "keys": [], "evidence": []},
    )


def _act(run_id: str, step: int) -> ActMemory:
    observation = ActMemory.Observation(facts={}, step=step, scene="")
    return ActMemory(
        before=observation,
        action="up",
        after=observation,
        step=step,
        task_id="t1",
        task_goal_id="g1",
        run_id=run_id,
        episode_id="e1",
        observations=[],
        outcome=None,
        before_frame=None,
        after_frame=None,
    )


def test_memorize_deduplicates_episode_and_task_by_full_run_path(tmp_path: Path) -> None:
    capability = _capability(tmp_path)
    records = [
        {"kind": "episode", "payload": _episode(run_id).model_dump()} for run_id in ("r1", "r2")
    ] + [{"kind": "task", "payload": _task(run_id).model_dump()} for run_id in ("r1", "r2")]

    stored = capability.memorize(records)
    duplicate = capability.memorize(records)

    assert len(stored) == 4
    assert [
        row["run_id"] for run_id in ("r1", "r2") for row in capability.index({"run_id": run_id})
    ] == [
        "r1",
        "r2",
    ]
    assert {row["run_id"] for row in capability.index({"episode_id": "e1"})} == {"r1", "r2"}
    assert duplicate == []
    assert duplicate.existing == [
        {"kind": "episode", "uuid": item["uuid"]} for item in stored[:2]
    ] + [{"kind": "task", "uuid": item["uuid"]} for item in stored[2:]]


def test_act_step_monotonicity_is_scoped_to_run_and_episode(tmp_path: Path) -> None:
    capability = _capability(tmp_path)
    capability.memorize([{"kind": "act", "payload": _act("r1", 8).model_dump()}])
    same_instance = capability.memorize([{"kind": "act", "payload": _act("r2", 1).model_dump()}])

    reopened = _capability(tmp_path)
    cache_miss = reopened.memorize([{"kind": "act", "payload": _act("r3", 1).model_dump()}])

    assert len(same_instance) == 1
    assert len(cache_miss) == 1
    with pytest.raises(AssertionError, match="run r2 episode e1"):
        capability.memorize([{"kind": "act", "payload": _act("r2", 0).model_dump()}])


def test_episode_index_child_count_uses_the_same_run(tmp_path: Path) -> None:
    capability = _capability(tmp_path)
    records = [
        {"kind": "episode", "payload": _episode(run_id).model_dump()} for run_id in ("r1", "r2")
    ] + [{"kind": "task", "payload": _task(run_id).model_dump()} for run_id in ("r1", "r2")]

    capability.memorize(records)
    rows_by_run = {run_id: capability.index({"run_id": run_id}) for run_id in ("r1", "r2")}

    assert [rows_by_run[run_id][0]["child_count"] for run_id in ("r1", "r2")] == [1, 1]
