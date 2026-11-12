"""规划、判定、人审及降级事件的记账请求。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from pokemon_agent.brain.interface import Decomposition, Goal, RunPlan
from pokemon_agent.schemas.harness.domain import TraceKind
from pokemon_agent.schemas.harness.domain.plan_entry import PlanEntry
from pokemon_agent.schemas.harness.domain.review_mark import ReviewMark
from pokemon_agent.schemas.harness.domain.termination import Termination

from .trace_meta import TraceMeta
from .TracePlanUpdate import TracePlanUpdate


class _DecisionReq(BaseModel):
    model_config = ConfigDict(extra="forbid")
    meta: TraceMeta


class FromHarnessToTraceToolAppendCallExhaustedReq(_DecisionReq):
    kind: Literal[TraceKind.CALL_EXHAUSTED]
    link: str


class FromHarnessToTraceToolAppendJudgeVerdictReq(_DecisionReq):
    kind: Literal[TraceKind.JUDGE_VERDICT]
    judge_reason: str
    termination: Termination | None = None
    decision: str | None = None
    judge_trigger: str | None = None
    planning_round: int | None = None
    fail_streak: int | None = None
    audit: str | None = None
    human_note: str = ""


class FromHarnessToTraceToolAppendPlanVerdictReq(_DecisionReq):
    kind: Literal[TraceKind.PLAN_VERDICT]
    pushed: list[str]
    updates: list[TracePlanUpdate]
    why: str
    human_note: str
    planning: RunPlan
    planning_round: int
    execution_order: list[str]


class FromHarnessToTraceToolAppendDecomposeVerdictReq(_DecisionReq):
    kind: Literal[TraceKind.DECOMPOSE_VERDICT]
    tasks: list[Goal]
    why: str
    human_note: str
    planning: Decomposition
    planning_round: int
    execution_order: list[str]


class FromHarnessToTraceToolAppendSettleGoalReq(_DecisionReq):
    kind: Literal[TraceKind.SETTLE_GOAL]
    goal: PlanEntry
    audit: str | None
    fail_streak: int | None


class FromHarnessToTraceToolAppendSettleTaskReq(_DecisionReq):
    kind: Literal[TraceKind.SETTLE_TASK]
    task_entry: PlanEntry
    audit: str | None
    abandoned: list[str]
    fail_streak: int | None


class FromHarnessToTraceToolAppendReviewReq(_DecisionReq):
    kind: Literal[TraceKind.REVIEW_INJECT, TraceKind.REVIEW_AUDIT]
    review: ReviewMark


class _FallbackReq(_DecisionReq):
    fallback_summary_source: str
    fallback_cause: str
    fallback_write_result: str
    fallback_failure_type: str | None = None


class FromHarnessToTraceToolAppendTaskFallbackReq(_FallbackReq):
    kind: Literal[TraceKind.TASK_SUMMARY_FALLBACK]
    fallback_act_count: int


class FromHarnessToTraceToolAppendEpisodeFallbackReq(_FallbackReq):
    kind: Literal[TraceKind.EPISODE_SUMMARY_FALLBACK]
    fallback_episode_id: str
    fallback_task_count: int


class FromHarnessToTraceToolAppendRunFallbackReq(_FallbackReq):
    kind: Literal[TraceKind.RUN_SUMMARY_FALLBACK]
    fallback_run_id: str
    fallback_episode_count: int


class FromHarnessToTraceToolAppendBudgetReq(_DecisionReq):
    kind: Literal[TraceKind.BUDGET_SKIPPED]
    node: str
    reason: str
