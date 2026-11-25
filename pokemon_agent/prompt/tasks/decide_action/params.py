"""决策的独立原料及帧、脚本签名。"""

from pydantic import BaseModel, Field

from ...actions import ActionSpaceRecord
from ...budget import BudgetRecord
from ...observation import ObservationRecord
from ...records import (
    ActRecord,
    BackgroundRecord,
    ChangeRecord,
    GoalDefinition,
)


class DecideActionParams(BaseModel):
    goals: list[GoalDefinition]
    observation: ObservationRecord
    space: ActionSpaceRecord
    memories: list[ActRecord] = Field(default_factory=list)
    knowledge: str = ""
    task_background: list[BackgroundRecord] = Field(default_factory=list)
    last_outcome: ActRecord.Outcome | None = None
    last_changes: list[ChangeRecord] = Field(default_factory=list)
    budget_context: list[BudgetRecord] = Field(default_factory=list)
    terrain_meanings: dict[str, str]
