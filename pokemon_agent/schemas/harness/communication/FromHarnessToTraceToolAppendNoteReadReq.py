"""Typed request to record the use of an external note."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..domain.trace_kind import TraceKind
from .trace_meta import TraceMeta


class FromHarnessToTraceToolAppendNoteReadReq(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal[TraceKind.NOTE_READ]
    meta: TraceMeta
    note_id: str
    scope: Literal["run", "episode"]
    layer: Literal["run", "episode"]
