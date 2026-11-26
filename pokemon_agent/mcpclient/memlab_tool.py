"""经已配置凭据的 McpClient 收发 memlab v3 原生字段。"""

from typing import Literal, Protocol

from pydantic import BaseModel, JsonValue, ValidationError

from .client import McpClient, McpToolError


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


class KnowledgeChunkHit(BaseModel):
    id: str
    source_path: str
    topic: str
    section: str
    text: str
    score: float
    source_type: str


class KnowledgeSearchUnavailable(RuntimeError):
    """memlab 知识检索未开启或当前不可用。"""


class _KnowledgeImportResult(BaseModel):
    count: int


class _KnowledgeSearchResult(BaseModel):
    hits: list[KnowledgeChunkHit]


class _MemlabErrorBody(BaseModel):
    code: str
    message: str


class MemlabOperations(Protocol):
    """门面与评测实例消费的 memlab 记忆和知识能力。"""

    def events_ingest(self, events: list[MemoryEvent]) -> IngestResult: ...
    def units_note(
        self, scope: str, description: str, body: str, stamp: dict[str, str] | None = None
    ) -> NoteCommit: ...
    def agent_retrieve(self, task: str, instructions: str = "") -> RetrieveResult: ...
    def knowledge_import(self, source_dir: str) -> int: ...
    def knowledge_search(self, query: str, limit: int) -> list[KnowledgeChunkHit]: ...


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

    def knowledge_import(self, source_dir: str) -> int:
        """导入服务端本地目录并返回块数；工具和传输错误原样抛出。"""
        result = self._client.call_tool_sync("knowledge_import", {"source_dir": source_dir})
        return _KnowledgeImportResult.model_validate(result).count

    def knowledge_search(self, query: str, limit: int) -> list[KnowledgeChunkHit]:
        """搜索原生知识块；服务端报告 search_unavailable 时抛具名异常。"""
        try:
            result = self._client.call_tool_sync(
                "knowledge_search", {"query": query, "limit": limit}
            )
        except McpToolError as error:
            unavailable = _search_unavailable(str(error))
            if unavailable is not None:
                raise unavailable from error
            raise
        return _KnowledgeSearchResult.model_validate(result).hits


def _search_unavailable(text: str) -> KnowledgeSearchUnavailable | None:
    """仅识别 memlab MCP 门面以 JSON 发回的稳定错误码。"""
    try:
        body = _MemlabErrorBody.model_validate_json(
            text.removeprefix("Error executing tool knowledge_search: ")
        )
    except ValidationError:
        return None
    return KnowledgeSearchUnavailable(body.message) if body.code == "search_unavailable" else None
