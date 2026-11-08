"""summarize 的独立原料契约。"""

from pydantic import BaseModel, Field

from ...records import GoalDefinition, TaskRecord, TreeNodeRecord, VerdictRecord


class SummarizeParams(BaseModel):
    goal: GoalDefinition
    entries: list[TaskRecord]
    verdicts: list[VerdictRecord] = Field(default_factory=list)
    knowledge: str
    episode_background: list[TreeNodeRecord]
    termination: str
    success: bool
    judge_reason: str = ""
    steps: int
    max_steps: int
