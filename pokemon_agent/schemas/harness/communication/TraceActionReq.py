"""task 决策、执行和观测事件的记账请求。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

from pokemon_agent.brain.interface import Action
from pokemon_agent.schemas.harness.domain import TraceKind
from pokemon_agent.world import FrameObservation, RamReadout

from .script_outcome import ScriptToolReport
from .trace_meta import TraceMeta


class _ActionReq(BaseModel):
    model_config = ConfigDict(extra="forbid")

    meta: TraceMeta


class FromHarnessToTraceToolAppendWarningReq(_ActionReq):
    kind: Literal[TraceKind.WARNING]
    warning_code: str
    warning_detail: str


class FromHarnessToTraceToolAppendSenseFrameReq(_ActionReq):
    kind: Literal[TraceKind.SENSE_FRAME]
    obs: FrameObservation
    frame: str | None = None
    ram: RamReadout | None = None


class FromHarnessToTraceToolAppendChooseVerdictReq(_ActionReq):
    kind: Literal[TraceKind.CHOOSE_VERDICT]
    action: Action
    human_note: str = ""


class FromHarnessToTraceToolAppendActCallReq(_ActionReq):
    kind: Literal[TraceKind.ACT_CALL]
    action: Action
    report: ScriptToolReport | None = None

    @model_validator(mode="after")
    def check_report_matches_action(self) -> "FromHarnessToTraceToolAppendActCallReq":
        """脚本动作须带报告，按键动作不得带报告。"""
        assert (self.action.script is not None) == (self.report is not None), (
            "script actions must have a report; key actions must not"
        )
        return self


class FromHarnessToTraceToolAppendCheckStallReq(_ActionReq):
    kind: Literal[TraceKind.CHECK_STALL]
    stall_key: str
    stall_count: int


class FromHarnessToTraceToolAppendGetActionSpaceReq(_ActionReq):
    kind: Literal[TraceKind.GET_ACTION_SPACE]
    names: list[str]


class FromHarnessToTraceToolAppendAdvanceStepReq(_ActionReq):
    kind: Literal[TraceKind.ADVANCE_STEP]
    next_step: int
