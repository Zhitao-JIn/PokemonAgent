"""Partially expanded task, episode, and run memory tree nodes."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .episode_memory import EpisodeMemory
from .index_row import MemoryIndexRow
from .run_memory import RunMemory
from .task_memory import TaskMemory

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
