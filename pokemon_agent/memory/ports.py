"""静态知识搜索与源记录读取契约。"""

from typing import Any, NamedTuple, Protocol


class KnowledgeHit(NamedTuple):
    """A ranked knowledge UUID and its backend relevance score."""

    uuid: str
    score: float


class KnowledgeSourceRecord(NamedTuple):
    """The metadata, payload, and text of one source Markdown record."""

    metadata: dict[str, Any]
    payload: dict[str, Any]
    text: str


class KnowledgeStorePort(Protocol):
    """Read-only search and source lookup for static knowledge."""

    def search(self, query: str, limit: int) -> list[KnowledgeHit]:
        """Return up to limit hits in rank order.

        Require a nonblank query and positive limit. Backend failures raise
        KnowledgeBackendUnavailable and malformed source raises MemoryRecordParseError.
        """
        ...

    def get(self, uuid: str) -> KnowledgeSourceRecord | None:
        """Read a source record by UUID, or return None if absent.

        Require a nonempty UUID. Malformed source raises MemoryRecordParseError.
        """
        ...
