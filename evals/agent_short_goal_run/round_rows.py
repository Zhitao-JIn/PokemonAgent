"""Normalize task-level Inspect metadata into one report row per run time."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def metadata_rows(metadata: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Return flat per-time metadata, preserving legacy single-run score metadata."""
    attempts = metadata.get("attempts")
    if not isinstance(attempts, list):
        return [metadata]
    rows: list[Mapping[str, Any]] = []
    for attempt in attempts:
        if not isinstance(attempt, Mapping):
            continue
        metrics = attempt.get("e2e_metrics")
        if not isinstance(metrics, Mapping):
            continue
        rows.append(
            {
                "sample_id": metadata.get("sample_id"),
                "epoch": attempt.get("time_index"),
                "sample_ids": metadata.get("sample_ids"),
                "e2e_metrics": metrics,
            }
        )
    return rows
