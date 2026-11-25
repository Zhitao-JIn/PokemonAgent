"""经已配置凭据的 McpClient 收发 memlab v3 原生字段。"""

from typing import Literal, Protocol

from pydantic import BaseModel, JsonValue

from .client import McpClient


class MemoryEvent(BaseModel):
    schema_version: Literal["3"] = "3"
    id: str
    scope: str
    seq: int
    kind: str
    text: str
    payload: dict[str, JsonValue]
    occurred_at: str


class Rejection(BaseModel):
    id: str
    code: str
    message: str


class IngestResult(BaseModel):
    stored: int
    existing: int
    rejected: list[Rejection]


class UnitNote(BaseModel):
    scope: str
    description: str
    stamp: dict[str, str]
    body: str


class NoteCommit(BaseModel):
    commit: str


class NoteText(BaseModel):
    id: str
    scope: str | None = None
    title: str
    description: str
    text: str


class RetrieveResult(BaseModel):
    commit: str
    notes: list[NoteText]
    reason: str
    usage: dict[str, JsonValue]
    error: str | None


class MemlabOperations(Protocol):
    """门面和种子装载器消费的三项远端能力。"""

    def events_ingest(self, events: list[MemoryEvent]) -> IngestResult: ...
    def units_note(
        self, scope: str, description: str, body: str, stamp: dict[str, str] | None = None
    ) -> NoteCommit: ...
    def agent_retrieve(self, task: str, instructions: str = "") -> RetrieveResult: ...


class MemlabMcpTool:
    def __init__(self, client: McpClient) -> None:
        self._client = client

    def events_ingest(self, events: list[MemoryEvent]) -> IngestResult:
        arguments = {"events": [event.model_dump(mode="json") for event in events]}
        return IngestResult.model_validate(self._client.call_tool_sync("events_ingest", arguments))

    def events_list(
        self, scope: str, after_seq: int | None = None, limit: int = 100
    ) -> list[MemoryEvent]:
        """读取作用域下按叶单元自然序和步号排序的事件。"""
        arguments = {"scope": scope, "limit": limit}
        if after_seq is not None:
            arguments["after_seq"] = after_seq
        result = self._client.call_tool_sync("events_list", arguments)
        return [MemoryEvent.model_validate(event) for event in result["events"]]

    def units_note(
        self, scope: str, description: str, body: str, stamp: dict[str, str] | None = None
    ) -> NoteCommit:
        arguments = {"scope": scope, "description": description, "body": body}
        if stamp is not None:
            arguments["stamp"] = stamp
        return NoteCommit.model_validate(self._client.call_tool_sync("units_note", arguments))

    def agent_retrieve(self, task: str, instructions: str = "") -> RetrieveResult:
        result = self._client.call_tool_sync(
            "agent_retrieve", {"task": task, "instructions": instructions}
        )
        return RetrieveResult.model_validate(result)
