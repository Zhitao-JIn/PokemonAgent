"""Stable directory row for a persisted memory record."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory, TaskMemory
from pokemon_agent.schemas.memory.datastore.task_memory import MemoryIndex


class TaskStamp(BaseModel):
    """Source-chapter outcome and size fields for a task index row."""

    model_config = ConfigDict(extra="forbid")

    termination: str
    steps_used: int = Field(ge=0)
    total_acts: int = Field(ge=0)


class EpisodeStamp(BaseModel):
    """Source-chapter outcome and size fields for an episode index row."""

    model_config = ConfigDict(extra="forbid")

    termination: str
    steps: int = Field(ge=0)
    acts_used: int = Field(ge=0)


class RunStamp(BaseModel):
    """Source-chapter outcome and size fields for a run index row."""

    model_config = ConfigDict(extra="forbid")

    termination: str
    episodes: int = Field(ge=0)
    succeeded: int = Field(ge=0)


class ActStamp(BaseModel):
    """Step coordinate for an act index row; acts never enter memory trees."""

    model_config = ConfigDict(extra="forbid")

    step: int


MemoryStamp = TaskStamp | EpisodeStamp | RunStamp | ActStamp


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
    stamp: MemoryStamp
    child_count: int = 0
    has_detail: bool
    created_order: int

    @model_validator(mode="after")
    def validate_stamp_kind(self) -> MemoryIndexRow:
        """Keep the stamp shape aligned with the row's memory kind."""
        expected = {
            "task": TaskStamp,
            "episode": EpisodeStamp,
            "run": RunStamp,
            "act": ActStamp,
        }[self.kind]
        if not isinstance(self.stamp, expected):
            raise ValueError(f"{self.kind} row requires {expected.__name__}")
        return self


MemoryTreeBody = TaskMemory | EpisodeMemory | RunMemory


class MemoryTreeNode(BaseModel):
    """One index row with an optional body and recursively visible children."""

    model_config = ConfigDict(extra="forbid")

    row: MemoryIndexRow
    body: MemoryTreeBody | None = None
    children: list[MemoryTreeNode] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_node(self) -> MemoryTreeNode:
        """Enforce folded shape, body kind, frame omission, and direct parentage."""
        if self.row.kind == "act":
            raise ValueError("act rows cannot enter a memory tree")
        if self.body is None:
            if self.children:
                raise ValueError("a folded memory tree node cannot have children")
            return self

        expected = {"task": TaskMemory, "episode": EpisodeMemory, "run": RunMemory}[self.row.kind]
        if not isinstance(self.body, expected):
            raise ValueError(f"{self.row.kind} node requires {expected.__name__} body")
        frame_fields = ("first_frame", "last_frame")
        if any(getattr(self.body, field, None) is not None for field in frame_fields):
            raise ValueError("memory tree bodies must omit first_frame and last_frame")
        for child in self.children:
            if child.row.parent_id != self.row.id:
                raise ValueError("child row parent_id must equal the parent row id")
        return self
