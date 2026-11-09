"""Report which source locator fields a candidate case still lacks."""

from __future__ import annotations

from .node_case import NodeCase

_UNKNOWN = {"", "unknown"}


def missing_source_fields(case: NodeCase) -> list[str]:
    """List the locator fields a frozen case still lacks."""
    source = case.source
    missing: list[str] = []
    if source.trace_uuid in _UNKNOWN:
        missing.append("trace_uuid")
    if source.trace_file in _UNKNOWN:
        missing.append("trace_file")
    if source.task_id in _UNKNOWN and case.layer == "task":
        missing.append("task_id")
    if source.trace_seq == 0:
        missing.append("trace_seq")
    if "unknown" in {case.prompt.task, case.prompt.version, case.prompt.hash}:
        missing.append("prompt_identity")
    if not case.prompt.text:
        missing.append("prompt_text")
    if not case.baseline_output:
        missing.append("baseline_output")
    return missing


__all__ = ["missing_source_fields"]
