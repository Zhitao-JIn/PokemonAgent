"""Run 与 episode 计划表共用的一行目标及其编排状态。"""

from __future__ import annotations

from pydantic import BaseModel, Field

from pokemon_agent.brain import Goal

from .entry_status import EntryStatus


class PlanEntry(BaseModel):
    """计划表的一行，目标身份始终来自 `goal.goal_id`。"""

    goal: Goal
    status: EntryStatus = EntryStatus.PENDING
    attempts: int = Field(default=0, ge=0)
    last_child_id: str | None = None
    note: str = ""
    overturned: bool = False
    round: int = Field(default=1, ge=1)
    eval_frozen_subgoals: list[Goal] = Field(default_factory=list)


__all__ = ["PlanEntry"]
