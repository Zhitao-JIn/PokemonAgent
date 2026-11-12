"""harness 向 trace 门面交付一组模型调用账。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from pokemon_agent.schemas.harness.domain import TraceKind

from .ModelCall import ModelCall
from .trace_meta import TraceMeta


class FromHarnessToTraceToolAppendCallReq(BaseModel):
    """同一链路的一组模型调用。"""

    model_config = ConfigDict(extra="forbid")

    kind: Literal[
        TraceKind.CHOOSE_CALL,
        TraceKind.PLAN_CALL,
        TraceKind.DECOMPOSE_CALL,
        TraceKind.SUMMARIZE_EPISODE_CALL,
        TraceKind.SUMMARIZE_TASK_CALL,
        TraceKind.SUMMARIZE_RUN_CALL,
        TraceKind.SELECT_EXPANSION_CALL,
    ]
    meta: TraceMeta
    calls: list[ModelCall]


class FromHarnessToTraceToolAppendJudgeCallReq(BaseModel):
    """判定链路的模型调用及可选判断依据。"""

    model_config = ConfigDict(extra="forbid")

    kind: Literal[TraceKind.JUDGE_CALL]
    meta: TraceMeta
    calls: list[ModelCall]
    why: str | None = None
