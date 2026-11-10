"""judge_success 的独立原始素材契约。"""

from typing import Literal

from pydantic import BaseModel, Field

from ...observation import ObservationRecord
from ...ram_observation import RamObservationRecord
from ...records import (
    ActRecord,
    EpisodeRecord,
    GoalDefinition,
    TaskRecord,
    TreeNodeRecord,
)


class JudgeParams(BaseModel):
    layer: Literal["task", "episode", "run"]
    goal: GoalDefinition
    act_memories: list[ActRecord] = Field(default_factory=list)
    task_memories: list[TaskRecord] = Field(default_factory=list)
    episode_memories: list[EpisodeRecord] = Field(default_factory=list)
    task_background: list[TreeNodeRecord] = Field(default_factory=list)
    episode_background: list[TreeNodeRecord] = Field(default_factory=list)
    run_background: list[TreeNodeRecord] = Field(default_factory=list)
    observation: ObservationRecord | None = None
    knowledge: str = ""
    ram_observations: list[RamObservationRecord] = Field(default_factory=list, max_length=5)
