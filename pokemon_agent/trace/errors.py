"""Errors raised while reading persisted trace events."""

from __future__ import annotations

from pathlib import Path


class TraceEventParseError(ValueError):
    """A JSON event file does not satisfy the current trace event contract."""

    def __init__(self, path: Path, reason: str) -> None:
        self.path = path
        super().__init__(f"cannot parse trace event at {path}: {reason}")


__all__ = ["TraceEventParseError"]
