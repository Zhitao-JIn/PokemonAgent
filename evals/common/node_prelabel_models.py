"""Typed proposal envelope and note helpers for prelabel output."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, StrictBool, StrictStr, model_validator

from .node_case import NodeCase, NodeLabel


class Candidate(BaseModel):
    """One pending NodeCase proposal with its mechanical rule and review needs."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    case: NodeCase
    rule_id: StrictStr
    proposed: NodeLabel
    needs_human_check: StrictBool
    notes: list[StrictStr]

    @model_validator(mode="after")
    def _proposal_matches_case(self) -> Candidate:
        """Keep the review proposal equal to the case's prefilled label."""
        if self.proposed != self.case.label:
            raise ValueError("candidate proposal must match case.label")
        return self


def case_id(
    tier: str, sample: str, time_index: int, node: str, step: int | None, rule: str, uuid: str
) -> str:
    """Create a stable ID for a mined call."""
    safe_sample = re.sub(r"[^A-Za-z0-9_-]+", "_", sample)
    safe_rule = re.sub(r"[^A-Za-z0-9_-]+", "_", rule.lower())
    return f"{tier}_{safe_sample}_t{time_index}_{node}_{step or 0}_{safe_rule}_{uuid[:8]}"


def candidate_step(candidate: Candidate | None) -> int | None:
    """Read a mined trace step from its stable note field."""
    if candidate is None:
        return None
    note = next((value for value in candidate.notes if value.startswith("trace_step:")), "")
    try:
        return int(note.removeprefix("trace_step:"))
    except ValueError:
        return None


def note_value(notes: Sequence[str], prefix: str) -> str:
    """Find a note value by prefix for review output."""
    return next((note.removeprefix(prefix) for note in notes if note.startswith(prefix)), "unknown")


def json_value(value: object) -> str:
    """Serialize a value deterministically for evidence and review output."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


__all__ = [
    "Candidate",
    "candidate_step",
    "case_id",
    "json_value",
    "note_value",
]
