"""Errors raised while reading persisted memory records."""

from __future__ import annotations


class MemoryRecordParseError(ValueError):
    """A persisted memory record does not satisfy its kind's current schema."""

    def __init__(self, kind: str, uuid: str, reason: str) -> None:
        self.kind = kind
        self.uuid = uuid
        super().__init__(f"cannot parse {kind} memory record {uuid}: {reason}")


__all__ = ["MemoryRecordParseError"]
