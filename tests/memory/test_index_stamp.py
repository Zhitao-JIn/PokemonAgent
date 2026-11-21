"""Index rows carry source-chapter stamps and count actual direct children."""

from __future__ import annotations

import pytest
from _doubles.memory import DeterministicEmbedder, OverlapReranker
from pydantic import ValidationError

from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.schemas.memory import ActMemory, EpisodeMemory, RunMemory, TaskMemory
from pokemon_agent.schemas.memory.datastore.index_row import MemoryIndexRow
from tests._doubles.meilisearch_server import fake_knowledge_store


def test_index_stamps_and_child_counts_come_from_stored_records(tmp_path) -> None:
    capability = MemoryCapability(
        DeterministicEmbedder(),
        OverlapReranker(),
        memory_root=tmp_path,
        knowledge_store=fake_knowledge_store(tmp_path),
        fuse_multiplier=3,
        fuse_floor=10,
    )
    run = RunMemory(
        run_id="r1",
        campaign_id="camp",
        run_goal="run goal",
        episodes=2,
        succeeded=1,
        termination="goal_done",
        summary="run summary",
        markdown="run detail",
        quality_score=0.5,
        quality_rationale="test",
        pointers=["stale-pointer"],
        index={"headline": "run", "keys": [], "evidence": []},
        acts_used=0,
        reason="",
        summary_source="llm",
    )
    episodes = [
        EpisodeMemory(
            run_id="r1",
            episode_id=episode_id,
            goal=f"goal {episode_id}",
            steps=3 if episode_id == "e1" else 1,
            acts_used=7 if episode_id == "e1" else 2,
            termination="stalled" if episode_id == "e1" else "goal_done",
            summary=f"summary {episode_id}",
            markdown=f"detail {episode_id}",
            quality_score=0.5,
            quality_rationale="test",
            pointers=["stale-pointer"],
            index={"headline": episode_id, "keys": [], "evidence": []},
            run_goal="",
            episode_goal_id="",
            reason="",
            summary_source="llm",
        )
        for episode_id in ("e1", "e2")
    ]
    tasks = [
        TaskMemory(
            run_id="r1",
            episode_id="e1",
            task_id=task_id,
            goal=f"goal {task_id}",
            termination="budget_exhausted" if task_id == "t1" else "goal_done",
            steps_used=12 if task_id == "t1" else 2,
            total_acts=0 if task_id == "t1" else 12,
            summary=f"summary {task_id}",
            quality_score=0.5,
            quality_rationale="test",
            facts=[],
            pointers=["stale-pointer"],
            index={"headline": task_id, "keys": [], "evidence": []},
            task_goal_id="",
            reason="",
            summary_source="llm",
        )
        for task_id in ("t1", "t2")
    ]
    observation = ActMemory.Observation(step=9, scene="")
    act = ActMemory(
        before=observation,
        after=observation,
        action="a",
        step=9,
        run_id="r1",
        episode_id="e1",
        task_id="t1",
        observations=[],
        outcome=None,
        task_goal_id="",
        before_frame=None,
        after_frame=None,
    )
    capability.memorize(
        [
            {"kind": "run", "payload": run.model_dump()},
            *({"kind": "episode", "payload": item.model_dump()} for item in episodes),
            *({"kind": "task", "payload": item.model_dump()} for item in tasks),
            {"kind": "act", "payload": act.model_dump()},
        ]
    )

    run_row = capability.index({"campaign_id": "camp"})[0]
    episode_rows = capability.index({"run_id": "r1"})
    task_rows = capability.index({"episode_id": "e1"})
    act_row = capability.index({"task_id": "t1"})[0]

    assert run_row["stamp"] == {"termination": "goal_done", "episodes": 2, "succeeded": 1}
    assert run_row["child_count"] == 2
    assert [row["stamp"] for row in episode_rows] == [
        {"termination": "stalled", "steps": 3, "acts_used": 7},
        {"termination": "goal_done", "steps": 1, "acts_used": 2},
    ]
    assert [row["child_count"] for row in episode_rows] == [2, 0]
    assert [row["stamp"] for row in task_rows] == [
        {"termination": "budget_exhausted", "steps_used": 12, "total_acts": 0},
        {"termination": "goal_done", "steps_used": 2, "total_acts": 12},
    ]
    assert [row["child_count"] for row in task_rows] == [0, 0]
    assert act_row["stamp"] == {"step": 9}
    assert act_row["child_count"] == 0


def test_index_row_requires_a_stamp_matching_its_kind() -> None:
    fields = {
        "id": "row",
        "kind": "task",
        "parent_id": "e1",
        "index": {"headline": "", "keys": [], "evidence": []},
        "has_detail": True,
        "created_order": 0,
    }

    with pytest.raises(ValidationError):
        MemoryIndexRow(**fields)
    with pytest.raises(ValidationError, match="task row requires TaskStamp"):
        MemoryIndexRow(**fields, stamp={"step": 1})
