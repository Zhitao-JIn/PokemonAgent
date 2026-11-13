"""harness 机械结算及判定文案的素材与结果契约。"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaskFacts(_Contract):
    task_id: str
    termination: str
    steps: int


class EpisodeFacts(_Contract):
    episode_id: str
    termination: str
    tasks: int


class TaskFallbackInput(_Contract):
    kind: Literal["task_fallback"]
    act_count: int
    cause: Literal["summary_retries_exhausted", "graph_error"]
    scene: str


class EpisodeFallbackInput(_Contract):
    kind: Literal["episode_fallback"]
    termination: str
    act_count: int
    tasks: list[TaskFacts]


class RunFallbackInput(_Contract):
    kind: Literal["run_fallback"]
    episodes: list[EpisodeFacts]


class TaskMechanicalInput(_Contract):
    kind: Literal["task_mechanical"]
    goal: str
    termination: str
    steps: int


class JudgeReasonInput(_Contract):
    kind: Literal["judge_reason"]
    layer: Literal["task", "episode", "run"]
    termination: str | None
    verdict_reason: str | None
    overturn_note: str | None


class ErrorReasonInput(_Contract):
    kind: Literal["error_reason"]
    context: Literal["task", "episode", "summary"]


HarnessTextInput = Annotated[
    TaskFallbackInput
    | EpisodeFallbackInput
    | RunFallbackInput
    | TaskMechanicalInput
    | JudgeReasonInput
    | ErrorReasonInput,
    Field(discriminator="kind"),
]


class HarnessTextParams(_Contract):
    value: HarnessTextInput


class _FallbackText(_Contract):
    summary: str
    quality_rationale: str
    headline: str
    keys: list[str]


class TaskFallbackText(_FallbackText):
    kind: Literal["task_fallback"]
    fact_text: str


class EpisodeFallbackText(_FallbackText):
    kind: Literal["episode_fallback"]


class RunFallbackText(_FallbackText):
    kind: Literal["run_fallback"]


class MechanicalText(_Contract):
    kind: Literal["task_mechanical"]
    reason: str
    quality_rationale: str


class ReasonText(_Contract):
    kind: Literal["judge_reason", "error_reason"]
    reason: str


HarnessTextOutput = Annotated[
    TaskFallbackText | EpisodeFallbackText | RunFallbackText | MechanicalText | ReasonText,
    Field(discriminator="kind"),
]
