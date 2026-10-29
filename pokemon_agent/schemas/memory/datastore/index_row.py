"""Stable directory row for a persisted memory record."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from .task_memory import MemoryIndex


class MemoryIndexRow(BaseModel):
    """One navigable memory row, including its compact summary and index."""

    model_config = ConfigDict(extra="forbid")

    id: str
    kind: Literal["run", "episode", "task", "act"]
    parent_id: str
    campaign_id: str = ""
    run_id: str = ""
    episode_id: str = ""
    task_id: str = ""
    episode_goal_id: str = ""
    task_goal_id: str = ""
    goal: str = ""
    summary: str = ""
    index: MemoryIndex
    child_count: int = 0
    has_detail: bool
    created_order: int
