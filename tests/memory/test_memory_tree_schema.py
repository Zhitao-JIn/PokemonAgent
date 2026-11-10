"""MemoryTreeNode validates expansion state, body kinds, frames, and parentage."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from pokemon_agent.schemas.memory import EpisodeMemory, MemoryIndexRow, MemoryTreeNode, TaskMemory


def _row(identifier: str, kind: str, parent_id: str = "") -> MemoryIndexRow:
    stamps = {
        "task": {"termination": "stalled", "steps_used": 1, "total_acts": 1},
        "episode": {"termination": "stalled", "steps": 1, "acts_used": 1},
        "run": {"termination": "stalled", "episodes": 1, "succeeded": 0},
        "act": {"step": 1},
    }
    return MemoryIndexRow(
        id=identifier,
        kind=kind,
        parent_id=parent_id,
        index={"headline": identifier, "keys": [], "evidence": []},
        stamp=stamps[kind],
        has_detail=True,
        created_order=0,
    )


def _task(**overrides) -> TaskMemory:
    fields = {
        "run_id": "r1",
        "episode_id": "e1",
        "task_id": "t1",
        "task_goal_id": "tg1",
        "goal": "task goal",
        "termination": "stalled",
        "steps_used": 1,
        "total_acts": 1,
        "reason": "",
        "summary_source": "llm",
        "summary": "task summary",
        "quality_score": 0.5,
        "quality_rationale": "test",
        "facts": [],
        "pointers": [],
        "index": {"headline": "task", "keys": [], "evidence": []},
    }
    return TaskMemory(**fields, **overrides)


def _episode() -> EpisodeMemory:
    return EpisodeMemory(
        run_id="r1",
        episode_id="e1",
        goal="episode goal",
        steps=1,
        acts_used=1,
        termination="stalled",
        summary="episode summary",
        markdown="episode detail",
        quality_score=0.5,
        quality_rationale="test",
        pointers=[],
        index={"headline": "episode", "keys": [], "evidence": []},
        run_goal="",
        episode_goal_id="",
        reason="",
        summary_source="llm",
    )


def test_expanded_node_can_contain_an_independently_expanded_direct_child() -> None:
    parent_row = _row("episode-row", "episode")
    child = MemoryTreeNode(row=_row("task-row", "task", parent_row.id), body=_task())

    parent = MemoryTreeNode(row=parent_row, body=_episode(), children=[child])

    assert parent.body == _episode()
    assert parent.children[0].body == _task()


def test_folded_node_cannot_have_children() -> None:
    parent_row = _row("episode-row", "episode")
    child = MemoryTreeNode(row=_row("task-row", "task", parent_row.id))

    with pytest.raises(ValidationError, match="folded memory tree node"):
        MemoryTreeNode(row=parent_row, children=[child])


def test_act_rows_and_mismatched_bodies_are_rejected() -> None:
    with pytest.raises(ValidationError, match="act rows cannot enter"):
        MemoryTreeNode(row=_row("act-row", "act"))
    with pytest.raises(ValidationError, match="task node requires TaskMemory"):
        MemoryTreeNode(row=_row("task-row", "task"), body=_episode())


@pytest.mark.parametrize("frame_field", ["first_frame", "last_frame"])
def test_expanded_bodies_cannot_carry_frames(frame_field: str) -> None:
    with pytest.raises(ValidationError, match="must omit first_frame and last_frame"):
        MemoryTreeNode(row=_row("task-row", "task"), body=_task(**{frame_field: "frame"}))


def test_children_must_point_to_the_parent_row_id() -> None:
    child = MemoryTreeNode(row=_row("task-row", "task", "another-parent"))

    with pytest.raises(ValidationError, match="parent_id must equal"):
        MemoryTreeNode(row=_row("episode-row", "episode"), body=_episode(), children=[child])
