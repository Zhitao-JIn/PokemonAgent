"""summarize_task 的独立原料契约。"""

from pydantic import BaseModel, Field

from ...records import ActRecord, BackgroundRecord, GoalDefinition, VerdictRecord


class SummarizeTaskParams(BaseModel):
    goal: GoalDefinition
    task_id: str
    entries: list[ActRecord]
    verdicts: list[VerdictRecord] = Field(default_factory=list)
    knowledge: str
    task_background: list[BackgroundRecord]
    termination: str
    success: bool
    judge_reason: str = ""
    steps_used: int
    max_steps: int
