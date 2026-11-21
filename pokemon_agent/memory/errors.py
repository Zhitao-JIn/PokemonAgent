"""Memory module failures."""

from __future__ import annotations


class MemoryModuleError(Exception):
    """Base error for failures owned by memory."""


class KnowledgeBackendUnavailable(MemoryModuleError):
    """The remote knowledge backend could not complete an operation."""

    def __init__(self, url: str, reason: str) -> None:
        super().__init__(f"Meilisearch at {url}: {reason}")


class MemoryRecordParseError(MemoryModuleError, ValueError):
    """A persisted memory record does not satisfy its kind's current schema."""

    def __init__(self, kind: str, uuid: str, reason: str) -> None:
        self.kind = kind
        self.uuid = uuid
        super().__init__(f"cannot parse {kind} memory record {uuid}: {reason}")


__all__ = ["KnowledgeBackendUnavailable", "MemoryModuleError", "MemoryRecordParseError"]
