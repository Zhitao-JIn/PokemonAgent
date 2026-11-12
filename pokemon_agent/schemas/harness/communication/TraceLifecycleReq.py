"""run、episode 和 task 边界的记账请求。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from pokemon_agent.brain.interface import Goal
from pokemon_agent.schemas.harness.domain import TraceKind
from pokemon_agent.schemas.harness.domain.episode_io import EpisodeOutput
from pokemon_agent.schemas.harness.domain.task_io import TaskOutput

from .RunResp import RunResp
from .trace_meta import TraceMeta


class _LifecycleReq(BaseModel):
    model_config = ConfigDict(extra="forbid")

    meta: TraceMeta


class FromHarnessToTraceToolAppendRunStartReq(_LifecycleReq):
    kind: Literal[TraceKind.RUN_START]
    run_goals: list[Goal]
    run_goal: Goal | None = None


class FromHarnessToTraceToolAppendRunEndReq(_LifecycleReq):
    kind: Literal[TraceKind.RUN_END]
    outcome_run: RunResp


class FromHarnessToTraceToolAppendEpisodeStartReq(_LifecycleReq):
    kind: Literal[TraceKind.EPISODE_START]
    task: Goal


class FromHarnessToTraceToolAppendEpisodeEndReq(_LifecycleReq):
    kind: Literal[TraceKind.EPISODE_END]
    outcome_episode: EpisodeOutput


class FromHarnessToTraceToolAppendTaskStartReq(_LifecycleReq):
    kind: Literal[TraceKind.TASK_START]
    task: Goal
    task_goal_id: str
    total_acts: int


class FromHarnessToTraceToolAppendTaskEndReq(_LifecycleReq):
    kind: Literal[TraceKind.TASK_END]
    outcome_task: TaskOutput


class FromHarnessToTraceToolAppendLifecycleErrorReq(_LifecycleReq):
    kind: Literal[TraceKind.RUN_ERROR, TraceKind.EPISODE_ERROR, TraceKind.TASK_ERROR]
    error: str
