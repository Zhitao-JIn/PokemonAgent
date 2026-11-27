"""每种账的正文（`content`）读回来的类型化形状——`render.py` 的镜像，字段名以渲染函数为准。

落盘时标量一律是字符串（`"15"` / `"true"`），这里按真实类型声明，读回时由 pydantic 宽松转换；
本来就是结构化数据的（`facts` / `key` / `tasks` / `ram` …）直接是对象。
除调用账（正文由 brain / world 各自拼，键随链路变）外，一律 `extra="forbid"`：
渲染层多出或改名一个键，读侧当场报错，而不是静默漏读
（`tests/direct/trace/test_trace_parse.py` 逐种账做"渲染 → 解析"回环）。
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from pokemon_agent.world import (
    Facts,
    PlaceInWorld,
    RamReadout,
    StepObservation,
    TakeoverView,
    TaskScene,
)


class _Content(BaseModel):
    """正文的公共基类：多一个键就报错。"""

    model_config = ConfigDict(extra="forbid")


class RunStartContent(_Content):
    goals: list[str]
    success_criteria: list[str]
    run_goal: str = ""
    run_criteria: str = ""


class RunEndContent(_Content):
    total: int
    succeeded: int
    termination: str
    judge_reason: str


class ErrorEndContent(_Content):
    """`run_error` / `episode_error` / `task_error`：只带异常快照。"""

    error: str


class EpisodeStartContent(_Content):
    episode_goal_id: str
    goal: str
    success_criteria: str
    max_steps: int


class EpisodeEndContent(_Content):
    termination: str
    judge_reason: str
    tasks_used: int
    acts_used: int
    reason: str
    memory: dict[str, Any] | None = None
    """本局刚写进库的那条 `EpisodeMemory` 的正文（形状同 `write_episode_memory`）。

    `None` = 结算没带记忆（异常收场 / 空章 / `memorize` 报 `existing`）——
    渲染层那时**省略这个键**，读回来就是默认值。"""


class TaskStartContent(_Content):
    task_goal_id: str | None = None
    goal: str
    success_criteria: str
    max_steps: int
    total_acts: int


class TaskEndContent(_Content):
    task_goal_id: str | None = None
    termination: str
    judge_reason: str
    steps_used: int
    reason: str
    memory: dict[str, Any] | None = None
    """本 task 刚写进库的那条 `TaskMemory` 的正文（形状同 `write_task_memory`）。

    `None` = 结算没带记忆（异常收场 / 空章 / `memorize` 报 `existing`）——
    渲染层那时**省略这个键**，读回来就是默认值。"""


class TaskSummaryFallbackContent(_Content):
    task_id: str
    act_count: int
    summary_source: Literal["mechanical", "fallback_empty"]
    cause: Literal["summary_retries_exhausted", "graph_error"]
    write_result: Literal["success", "failure"]
    failure_type: str


class EpisodeSummaryFallbackContent(_Content):
    episode_id: str
    task_count: int = Field(ge=0)
    summary_source: Literal["mechanical", "fallback_empty"]
    cause: Literal["summary_retries_exhausted", "no_material", "graph_error"]
    write_result: Literal["success", "existing", "failure"]
    failure_type: str


class RunSummaryFallbackContent(_Content):
    run_id: str
    episode_count: int = Field(ge=0)
    summary_source: Literal["mechanical", "fallback_empty"]
    cause: Literal["summary_retries_exhausted", "no_material", "graph_error"]
    write_result: Literal["success", "existing", "failure"]
    failure_type: str


class SenseFrameContent(_Content):
    facts: Facts
    done: bool
    perceived: bool | None = None
    place: PlaceInWorld | None = None
    scene: TaskScene | None = None
    takeover: TakeoverView | None = None
    frame: str = ""
    ram: RamReadout | None = None


class ScriptCallContent(BaseModel):
    """脚本调用（`ScriptCall.model_dump()`）。"""

    name: str
    args: dict[str, str | int] = {}


class NoteReadContent(_Content):
    note_id: str
    scope: Literal["run", "episode"]
    layer: Literal["run", "episode"]


class ChooseVerdictContent(_Content):
    key: str | None = Field(default=None, min_length=1)
    script: ScriptCallContent | None = None

    @model_validator(mode="before")
    @classmethod
    def _discard_legacy_keys(cls, value: object) -> object:
        if isinstance(value, dict):
            return {key: item for key, item in value.items() if key not in {"audit", "human_note"}}
        return value

    @model_validator(mode="after")
    def _one_action_shape(self) -> ChooseVerdictContent:
        """Require exactly one key or script action."""
        if (self.key is not None) == (self.script is not None):
            raise ValueError("choose_verdict must contain exactly one of key or script")
        return self


class ActCallContent(_Content):
    """`act_call` 的正文——key / script 两形：

    key 形只有 `key`；script 形使用 `script`/`args`/`ok`/`code`，可带
    `data` 与 `observations`。两形恰好一个非空，由解析器按字段区分。
    """

    key: str | None = Field(default=None, min_length=1)
    script: str | None = None
    args: dict[str, str | int] = Field(default_factory=dict)
    ok: str | None = None
    code: str | None = None
    data: dict[str, Any] | None = None
    observations: list[StepObservation] | None = None

    @model_validator(mode="after")
    def _one_action_shape(self) -> ActCallContent:
        """Require exactly one key or script action."""
        if (self.key is not None) == (self.script is not None):
            raise ValueError("act_call must contain exactly one of key or script")
        return self


class CheckStallContent(_Content):
    stall_key: str
    stall_count: int


class JudgeVerdictContent(_Content):
    decision: str = ""
    judge_trigger: str = "normal"
    planning_round: str = ""
    termination: str
    fail_streak: str
    judge_reason: str

    @model_validator(mode="before")
    @classmethod
    def _discard_legacy_keys(cls, value: object) -> object:
        if isinstance(value, dict):
            return {key: item for key, item in value.items() if key not in {"audit", "human_note"}}
        return value


class DecomposedTask(_Content):
    task_id: str
    goal: str
    success_criteria: str
    max_steps: int


class DecomposeVerdictContent(_Content):
    planning: dict[str, Any] | None = None
    planning_round: str | None = None
    execution_order: list[str] | None = None
    tasks: list[DecomposedTask]
    why: str
    human_note: str


class PlanVerdictContent(_Content):
    planning: dict[str, Any] | None = None
    planning_round: str | None = None
    execution_order: list[str] | None = None
    pushed_goals: list[str]
    updates: list[Any]
    why: str
    human_note: str


class ModelCallContent(BaseModel):
    """九条链路的调用账：用量字段是公共的，其余键随链路而变（`why` / `verdicts` / `images`…）。"""

    model_config = ConfigDict(extra="allow")

    provider: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    reasoning_tokens: int = 0
    reasoning_content: str = ""
    ok: bool = True
    error: str = ""


class ReadSelectionContent(_Content):
    purpose: str
    round: int = Field(ge=1)
    catalog_count: int | None = Field(default=None, ge=0)
    filtered_ids: list[str] | None = None
    usage: dict[str, JsonValue] | None = None
    error: str | None = None
    memory_gap: bool = False
    selected_ids: list[str]
    reason: str
    source: Literal["progressive", "memory_module"]


class ReadExpansionContent(_Content):
    ids: list[str]
    returned_count: int = Field(ge=0)
    missing_count: int = Field(ge=0)
    body_characters: int = Field(ge=0)


class CallFailedContent(_Content):
    link: str
    exception: str
    reason: str


class CallExhaustedContent(_Content):
    link: str


class SummaryParseErrorContent(_Content):
    link: str
    reason: str


class WarningContent(_Content):
    link: str
    code: str
    detail: str


class SettleGoalContent(_Content):
    episode_goal_id: str
    status: str
    episode_id: str
    attempts: int
    note: str
    fail_streak: str


class OtherContent(BaseModel):
    """本版读侧还没建模的账：原样保留全部键。"""

    model_config = ConfigDict(extra="allow")


class EventMeta(BaseModel):
    """封套 `meta`：落盘层盖 `run_id` / `branch`，其余由 harness 自报。"""

    model_config = ConfigDict(extra="forbid")

    run_id: str
    branch: str = "main"
    source: str = ""
    episode_id: str = ""
    task_id: str = ""
    step: int = Field(default=0, ge=0)


__all__ = [
    "ScriptCallContent",
    "CallExhaustedContent",
    "CallFailedContent",
    "CheckStallContent",
    "ChooseVerdictContent",
    "DecomposeVerdictContent",
    "DecomposedTask",
    "EpisodeEndContent",
    "EpisodeStartContent",
    "ErrorEndContent",
    "EventMeta",
    "JudgeVerdictContent",
    "ModelCallContent",
    "ReadSelectionContent",
    "ReadExpansionContent",
    "OtherContent",
    "PlanVerdictContent",
    "ActCallContent",
    "RunEndContent",
    "RunStartContent",
    "SenseFrameContent",
    "SettleGoalContent",
    "SummaryParseErrorContent",
    "TaskEndContent",
    "TaskStartContent",
    "WarningContent",
]


class ReadRunMemoryContent(_Content):
    """run 记忆读账，形状与 episode 的 query/refs 检索账一致。"""

    query: str
    refs: list[str]
    timings: dict[str, float] | None = None


class IndexContent(_Content):
    headline: str = ""
    keys: list[str] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)


class WriteRunMemoryContent(_Content):
    """run 记忆派生正文，不含来源章坐标与计数。"""

    write_errors: list[str] = Field(default_factory=list)
    memory_gap: bool = False

    summary: str
    reason: str
    summary_source: Literal["llm", "mechanical", "fallback_empty"]
    reusable_patterns: list[str]
    critical_decisions: list[str]
    failure_points: list[str]
    quality_score: float
    quality_rationale: str
    applicable_scenes: list[str]
    tags: list[str]
    markdown: str
    index: IndexContent
