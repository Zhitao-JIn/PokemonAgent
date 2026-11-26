"""judge_success 的独立原始素材契约。"""

from typing import Literal

from pydantic import BaseModel, Field

from ...observation import ObservationRecord
from ...records import (
    ActRecord,
    BackgroundRecord,
    EpisodeRecord,
    GoalDefinition,
    TaskRecord,
)


class JudgeParams(BaseModel):
    layer: Literal["task", "episode", "run"]
    goal: GoalDefinition
    act_memories: list[ActRecord] = Field(default_factory=list)
    task_memories: list[TaskRecord] = Field(default_factory=list)
    episode_memories: list[EpisodeRecord] = Field(default_factory=list)
    task_background: list[BackgroundRecord] = Field(default_factory=list)
    episode_background: list[BackgroundRecord] = Field(default_factory=list)
    run_background: list[BackgroundRecord] = Field(default_factory=list)
    observation: ObservationRecord | None = None
    ram: str | None = None
    knowledge: str = ""
