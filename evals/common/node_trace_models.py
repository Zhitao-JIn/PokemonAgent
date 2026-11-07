"""Typed trace event and pairing models used by node trace readers."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TraceMeta(BaseModel):
    model_config = ConfigDict(extra="allow")

    run_id: str | None = None
    source: str | None = None
    episode_id: str | None = None
    task_id: str | None = None
    step: int | str | None = None


class ScriptAction(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    args: dict[str, object] = Field(default_factory=dict)


class SequenceAction(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: str
    times: int | str = 1
    args: dict[str, object] = Field(default_factory=dict)


class TraceContent(BaseModel):
    model_config = ConfigDict(extra="allow")

    raw: str | None = None
    prompt: str | None = None
    prompt_task: str | None = None
    prompt_version: str | None = None
    prompt_hash: str | None = None
    images: list[str] = Field(default_factory=list)
    sequence: list[SequenceAction] = Field(default_factory=list)
    script: ScriptAction | str | None = None
    args: dict[str, object] = Field(default_factory=dict)
    code: str | int | None = None
    data: dict[str, object] | None = None
    before: dict[str, object] | None = None
    after: dict[str, object] | None = None
    facts: dict[str, object] = Field(default_factory=dict)
    place: dict[str, object] | None = None
    ram: dict[str, object] | None = None
    observations: list[dict[str, object]] = Field(default_factory=list)
    scene: str | None = None
    decision: str | None = None
    termination: str | None = None
    judge_trigger: str | None = None
    stall_count: str | int | None = None
    stall_key: str | None = None


class TraceEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    uuid: str
    seq: int
    kind: str
    type: str
    started_at: float
    ended_at: float
    meta: TraceMeta
    content: TraceContent
    file: str


class TraceParseFailure(BaseModel):
    file: str
    error_type: str
    message: str


class RunTrace(BaseModel):
    run_directory: str
    run_id: str
    file_count: int
    events: list[TraceEvent]
    parse_failures: list[TraceParseFailure]


class NodeCallPair(BaseModel):
    node: Literal["choose", "judge"]
    layer: Literal["task", "episode", "run", "unknown"]
    call: TraceEvent
    verdict: TraceEvent | None = None
    act_events: list[TraceEvent] = Field(default_factory=list)
    next_stall: TraceEvent | None = None


class PairedRunTrace(BaseModel):
    choose_calls: list[NodeCallPair]
    judge_calls: list[NodeCallPair]
    choose_missing_verdicts: int
    choose_missing_acts: int
    judge_missing_verdicts: int


__all__ = [
    "NodeCallPair",
    "PairedRunTrace",
    "RunTrace",
    "ScriptAction",
    "SequenceAction",
    "TraceContent",
    "TraceEvent",
    "TraceMeta",
    "TraceParseFailure",
]
