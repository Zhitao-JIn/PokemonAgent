"""judge_success 的独立原始素材契约。"""

from pydantic import BaseModel, Field

from ...observation import ObservationRecord
from ...ram_observation import RamObservationRecord
from ...records import (
    ActRecord,
    EpisodeRecord,
    GoalDefinition,
    GoalRecord,
    PlanningRecord,
    RunRecord,
    TaskRecord,
    TaskTableRecord,
    TreeNodeRecord,
)


class JudgeParams(BaseModel):
    goal: GoalDefinition
    goal_table: list[GoalRecord] = Field(default_factory=list)
    latest_planning: PlanningRecord | None = None
    planning_round: int = 0
    trigger: str = ""
    act_memories: list[ActRecord] = Field(default_factory=list)
    task_memories: list[TaskRecord] = Field(default_factory=list)
    task_table: list[TaskTableRecord] = Field(default_factory=list)
    episode_memories: list[EpisodeRecord] = Field(default_factory=list)
    task_background: list[TreeNodeRecord] | list[TaskRecord] = Field(default_factory=list)
    episode_background: list[TreeNodeRecord] | list[EpisodeRecord] = Field(default_factory=list)
    run_background: list[TreeNodeRecord] | list[RunRecord] = Field(default_factory=list)
    observation: ObservationRecord | None = None
    knowledge: str = ""
    allow_interrupt: bool = False

    ram_observations: list[RamObservationRecord] = Field(default_factory=list, max_length=5)
