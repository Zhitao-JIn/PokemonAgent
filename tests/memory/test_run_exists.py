"""Run id existence probing over the persisted run-owned memory families."""

from __future__ import annotations

from _doubles.memory import DeterministicEmbedder, OverlapReranker

from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.schemas.memory import ActMemory, TaskMemory
from tests._doubles.meilisearch_server import fake_knowledge_store


def _capability(memory_root) -> MemoryCapability:
    return MemoryCapability(
        DeterministicEmbedder(),
        OverlapReranker(),
        memory_root=memory_root,
        knowledge_store=fake_knowledge_store(memory_root),
        fuse_multiplier=3,
        fuse_floor=10,
    )


def _act(run_id: str) -> dict:
    observation = ActMemory.Observation(facts={"overlay": "none"}, step=1, scene="")
    return ActMemory(
        before=observation,
        action="up",
        after=observation,
        step=1,
        task_id="task-1",
        task_goal_id="goal-1",
        run_id=run_id,
        episode_id="episode-1",
        observations=[],
        outcome=None,
        before_frame=None,
        after_frame=None,
    ).model_dump()


def _task(run_id: str) -> dict:
    return TaskMemory(
        run_id=run_id,
        episode_id="episode-1",
        task_id="task-1",
        task_goal_id="goal-1",
        goal="走到草丛",
        termination="goal_done",
        reason="到达",
        summary_source="llm",
        steps_used=1,
        total_acts=1,
        summary="到达草丛边。",
        quality_score=0.5,
        quality_rationale="常规移动。",
        facts=[],
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
    ).model_dump()


def test_run_exists_is_false_for_an_empty_store(tmp_path) -> None:
    capability = _capability(tmp_path)

    assert capability.run_exists("r-empty") is False


def test_run_exists_finds_act_only_crash_residue(tmp_path) -> None:
    capability = _capability(tmp_path)
    capability.memorize([{"kind": "act", "payload": _act("r-act-only")}])

    assert capability.run_exists("r-act-only") is True
    assert capability.run_exists("r-alias") is False


def test_run_exists_finds_task_only_crash_residue(tmp_path) -> None:
    capability = _capability(tmp_path)
    capability.memorize([{"kind": "task", "payload": _task("r-task-only")}])

    assert capability.run_exists("r-task-only") is True
    assert capability.run_exists("r-alias") is False
