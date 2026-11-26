"""记忆检索、展开和写入事件的记账请求。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue
from typing_extensions import TypedDict

from pokemon_agent.schemas.harness.domain import TraceKind
from pokemon_agent.schemas.memory import ActMemory, EpisodeMemory, RunMemory, TaskMemory

from .trace_meta import TraceMeta


class RetrievalTimings(TypedDict, total=False):
    __pydantic_config__ = ConfigDict(extra="forbid")

    prepare: float
    bm25: float
    vector: float
    rrf: float
    rerank: float


class _MemoryReq(BaseModel):
    model_config = ConfigDict(extra="forbid")
    meta: TraceMeta


class FromHarnessToTraceToolAppendRetrieveReq(_MemoryReq):
    kind: Literal[
        TraceKind.READ_ACT_MEMORY,
        TraceKind.READ_TASK_MEMORY,
        TraceKind.READ_EPISODE_MEMORY,
        TraceKind.READ_RUN_MEMORY,
        TraceKind.READ_KNOWLEDGE,
        TraceKind.ABSORB_WORKING_SET,
    ]
    query: str
    refs: list[str]
    started_at: float | None = None
    ended_at: float | None = None
    timings: RetrievalTimings | None = None


class FromHarnessToTraceToolAppendReadSelectionReq(_MemoryReq):
    kind: Literal[TraceKind.READ_SELECTION]
    purpose: str
    selection_round: int
    catalog_count: int | None = None
    filtered_ids: list[str] | None = None
    usage: dict[str, JsonValue] | None = None
    error: str | None = None
    memory_gap: bool = False
    selected_ids: list[str]
    selection_reason: str
    selection_source: str
    started_at: float | None = None
    ended_at: float | None = None


class FromHarnessToTraceToolAppendReadExpansionReq(_MemoryReq):
    kind: Literal[TraceKind.READ_EXPANSION]
    expanded_ids: list[str]
    returned_count: int
    missing_count: int
    body_characters: int
    started_at: float | None = None
    ended_at: float | None = None


class _MemoryWriteReq(_MemoryReq):
    write_errors: list[str] = Field(default_factory=list)
    memory_gap: bool = False


class FromHarnessToTraceToolAppendWriteActReq(_MemoryWriteReq):
    write_deferred: bool = False
    write_recovery: bool = False
    kind: Literal[TraceKind.WRITE_ACT_MEMORY]
    entry: ActMemory


class FromHarnessToTraceToolAppendWriteTaskReq(_MemoryWriteReq):
    kind: Literal[TraceKind.WRITE_TASK_MEMORY]
    memory: TaskMemory


class FromHarnessToTraceToolAppendWriteEpisodeReq(_MemoryWriteReq):
    kind: Literal[TraceKind.WRITE_EPISODE_MEMORY]
    memory: EpisodeMemory


class FromHarnessToTraceToolAppendWriteRunReq(_MemoryWriteReq):
    kind: Literal[TraceKind.WRITE_RUN_MEMORY]
    memory: RunMemory
