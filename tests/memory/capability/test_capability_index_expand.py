"""Directory, full record expansion, idempotent writes, and invalid-row reporting."""

from __future__ import annotations

import pytest
from _doubles.memory import DeterministicEmbedder, OverlapReranker

from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.schemas.memory import ActMemory, EpisodeMemory, RunMemory, TaskMemory


def _capability(root) -> MemoryCapability:
    return MemoryCapability(DeterministicEmbedder(), OverlapReranker(), memory_root=root)


def _run(run_id: str, markdown: str = "run detail") -> dict:
    return RunMemory(
        run_id=run_id,
        campaign_id="camp",
        run_goal="run goal",
        episodes=1,
        succeeded=1,
        summary="run summary",
        markdown=markdown,
        quality_score=0.5,
        quality_rationale="test",
        pointers=["ep"],
        index={"headline": "run index", "keys": [], "evidence": []},
        acts_used=0,
        termination="",
        reason="",
        summary_source="llm",
    ).model_dump()


def _episode(episode_id: str, *, markdown: str = "episode detail", goal_id: str = "eg") -> dict:
    return EpisodeMemory(
        run_id="r1",
        episode_id=episode_id,
        episode_goal_id=goal_id,
        goal="episode goal",
        steps=1,
        summary="episode summary" if markdown else "",
        markdown=markdown,
        quality_score=0.5,
        quality_rationale="test",
        pointers=["task"],
        index={"headline": "episode index", "keys": [], "evidence": []},
        run_goal="",
        acts_used=0,
        termination="",
        reason="",
        summary_source="llm",
    ).model_dump()


def _task(task_id: str = "t1") -> dict:
    return TaskMemory(
        run_id="r1",
        episode_id="e1",
        task_id=task_id,
        task_goal_id="tg",
        goal="task goal",
        steps_used=1,
        total_acts=2,
        summary="task summary",
        quality_score=0.5,
        quality_rationale="test",
        facts=[],
        pointers=[],
        index={"headline": "task index", "keys": [], "evidence": []},
        termination="",
        reason="",
        summary_source="llm",
    ).model_dump()


def _act(step: int = 1) -> dict:
    observation = ActMemory.Observation(facts={"overlay": "none"}, step=step, scene="")
    return ActMemory(
        before=observation,
        after=observation,
        action="up",
        step=step,
        run_id="r1",
        episode_id="e1",
        task_id="t1",
        task_goal_id="tg",
        observations=[],
        outcome=None,
        before_frame=None,
        after_frame=None,
    ).model_dump()


def test_index_lists_each_hierarchy_level_and_rejects_invalid_scopes(tmp_path) -> None:
    capability = _capability(tmp_path)
    capability.memorize(
        [{"kind": "run", "payload": _run("r10")}, {"kind": "run", "payload": _run("r2")}]
    )
    capability.memorize(
        [
            {"kind": "episode", "payload": _episode("e10")},
            {"kind": "episode", "payload": _episode("e2", markdown="")},
        ]
    )
    capability.memorize([{"kind": "task", "payload": _task()}, {"kind": "act", "payload": _act()}])

    run_rows = capability.index({"campaign_id": "camp"})
    episode_rows = capability.index({"run_id": "r1"})
    task_rows = capability.index({"episode_id": "e1"})
    act_rows = capability.index({"task_id": "t1"})

    assert [row["run_id"] for row in run_rows] == ["r2", "r10"]
    assert run_rows[0]["kind"] == "run" and run_rows[0]["parent_id"] == "camp"
    assert run_rows[0]["child_count"] == 0 and run_rows[0]["has_detail"] is True
    assert (
        run_rows[0]["summary"] == "run summary" and run_rows[0]["index"]["headline"] == "run index"
    )
    assert [row["episode_id"] for row in episode_rows] == ["e2", "e10"]
    assert episode_rows[0]["has_detail"] is False and episode_rows[0]["parent_id"] == "r1"
    assert task_rows[0]["parent_id"] == "e1" and task_rows[0]["task_goal_id"] == "tg"
    assert act_rows[0]["parent_id"] == "t1" and act_rows[0]["kind"] == "act"
    for scope in ({}, {"run_id": "r1", "episode_id": "e1"}, {"unknown": "x"}, {"run_id": ""}):
        with pytest.raises(AssertionError):
            capability.index(scope)


def test_expand_preserves_order_and_keeps_large_content(tmp_path) -> None:
    capability = _capability(tmp_path)
    stored = capability.memorize(
        [
            {"kind": "run", "payload": _run("r1", "x" * 100_000)},
            {"kind": "episode", "payload": _episode("e1")},
            {"kind": "task", "payload": _task()},
            {"kind": "act", "payload": _act()},
        ]
    )
    ids = [entry["uuid"] for entry in reversed(stored)]
    items, missing = capability.expand([ids[0], "absent", *ids[1:]])

    assert [item["uuid"] for item in items] == ids
    assert missing == ["absent"]
    assert len(items[-1]["content"]) == 100_000
    for item in items:
        expanded, missing = capability.expand([item["uuid"]])
        assert expanded == [item]
        assert missing == []
        assert set(item) == {"kind", "uuid", "score", "content", "payload"}


def test_run_and_episode_writes_keep_first_record_and_report_existing(tmp_path) -> None:
    capability = _capability(tmp_path)
    first = capability.memorize([{"kind": "run", "payload": _run("r1", "first")}])
    second = capability.memorize([{"kind": "run", "payload": _run("r1", "second")}])
    assert second == [] and second.existing == [{"kind": "run", "uuid": first[0]["uuid"]}]
    assert capability.expand([first[0]["uuid"]])[0][0]["content"] == "first"

    episode_first = capability.memorize([{"kind": "episode", "payload": _episode("e1")}])
    episode_again = capability.memorize(
        [{"kind": "episode", "payload": _episode("e1", markdown="replacement")}]
    )
    assert episode_again.existing == [{"kind": "episode", "uuid": episode_first[0]["uuid"]}]

    duplicates = capability.memorize(
        [
            {"kind": "task", "payload": _task("t1")},
            {"kind": "task", "payload": _task("t2")},
            {"kind": "act", "payload": _act()},
            {"kind": "act", "payload": _act()},
            {
                "kind": "knowledge",
                "payload": {
                    "topic": "x",
                    "text": "known",
                    "source": "test",
                    "run_id": "r1",
                    "episode_id": "e1",
                },
            },
            {
                "kind": "knowledge",
                "payload": {
                    "topic": "x",
                    "text": "known",
                    "source": "test",
                    "run_id": "r1",
                    "episode_id": "e1",
                },
            },
        ]
    )
    assert [record["kind"] for record in duplicates] == ["task", "task", "act", "act", "knowledge"]
    assert duplicates.existing == []


def test_task_writes_keep_first_record_and_report_existing(tmp_path) -> None:
    capability = _capability(tmp_path)
    first = capability.memorize([{"kind": "task", "payload": _task()}])
    replacement = _task()
    replacement["summary"] = "replacement summary"

    second = capability.memorize([{"kind": "task", "payload": replacement}])
    rows = capability.index({"episode_id": "e1"})
    items, missing = capability.expand([first[0]["uuid"]])

    assert second == [] and second.existing == [{"kind": "task", "uuid": first[0]["uuid"]}]
    assert len(rows) == 1
    assert items[0]["payload"]["summary"] == "task summary"
    assert missing == []


def test_task_and_act_metadata_is_filterable_and_invalid_act_records_raise(tmp_path) -> None:
    capability = _capability(tmp_path)
    capability.memorize([{"kind": "task", "payload": _task()}, {"kind": "act", "payload": _act()}])
    assert capability._store("task").filter({"task_id": "t1", "task_goal_id": "tg"})
    assert capability._store("act").filter({"task_id": "t1", "task_goal_id": "tg"})

    malformed_id = capability._store("act").put(
        metadata={
            "run_id": "r1",
            "episode_id": "e1",
            "task_id": "t1",
            "task_goal_id": "tg",
            "step": "2",
        },
        payload={"invalid": True},
        text="",
    )
    from pokemon_agent.memory import MemoryRecordParseError

    with pytest.raises(MemoryRecordParseError, match=f"act memory record {malformed_id}"):
        capability.index({"task_id": "t1"})
