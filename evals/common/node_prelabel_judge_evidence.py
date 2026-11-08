"""Quote the mechanical outcome recorded for one baseline attempt."""

from __future__ import annotations

import json
import re

from .node_case import EvidenceQuote
from .node_scan_config import ATTEMPTS_FILE
from .node_scan_models import Attempt


def mechanical_quote(attempt: Attempt) -> EvidenceQuote:
    """Quote the attempt row's mechanical_outcome field verbatim."""
    quote = _attempt_outcome_quote(attempt)
    return EvidenceQuote(field="attempts[].mechanical_outcome", quote=quote, phase="post_call")


def _attempt_outcome_quote(attempt: Attempt) -> str:
    text = ATTEMPTS_FILE.read_text(encoding="utf-8")
    array = re.search(r'"attempts"\s*:\s*\[', text)
    if array is None:
        raise ValueError("mechanical attempts array is missing")
    decoder = json.JSONDecoder()
    for row in _attempt_rows(text, array.end(), decoder):
        if _same_attempt(row[0], attempt):
            return _json_member_quote(row[1], "mechanical_outcome")
    raise ValueError(
        f"mechanical outcome evidence missing for {attempt.sample_id}#{attempt.time_index}"
    )


def _attempt_rows(
    text: str, position: int, decoder: json.JSONDecoder
) -> list[tuple[dict[str, object], str]]:
    rows: list[tuple[dict[str, object], str]] = []
    while position < len(text):
        position = _skip_json_delimiters(text, position)
        if position >= len(text) or text[position] == "]":
            return rows
        value, end = decoder.raw_decode(text, position)
        if isinstance(value, dict):
            rows.append((value, text[position:end]))
        position = end
    return rows


def _skip_json_delimiters(text: str, position: int) -> int:
    while position < len(text) and (text[position].isspace() or text[position] == ","):
        position += 1
    return position


def _same_attempt(row: dict[str, object], attempt: Attempt) -> bool:
    return (
        row.get("baseline") == attempt.baseline
        and row.get("sample_id") == attempt.sample_id
        and row.get("time_index") == attempt.time_index
    )


def _json_member_quote(text: str, field: str) -> str:
    match = re.search(re.escape(json.dumps(field)) + r"\s*:", text)
    if match is None:
        raise ValueError(f"mechanical outcome field {field!r} is missing")
    value_start = match.end()
    while value_start < len(text) and text[value_start].isspace():
        value_start += 1
    _, width = json.JSONDecoder().raw_decode(text[value_start:])
    return text[match.start() : value_start + width].strip()


__all__ = ["mechanical_quote"]
