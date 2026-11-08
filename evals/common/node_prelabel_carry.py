"""Carry confirmed candidates forward and keep rejected case ids out of the pool."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from .node_prelabel_models import Candidate

CONFIRMED = "confirmed"
REJECTED = "rejected"


class ReviewLedger:
    """Confirmed candidates from an earlier round plus the rejected case ids."""

    def __init__(self, decisions: Mapping[str, str], candidates: Mapping[str, Candidate]) -> None:
        self._decisions = dict(decisions)
        self._candidates = dict(candidates)

    @classmethod
    def load(cls, result_path: Path, bundle_paths: Sequence[Path]) -> ReviewLedger:
        """Read the reviewer's decisions and the bundle they were made against."""
        candidates: dict[str, Candidate] = {}
        for path in bundle_paths:
            candidates.update(_read_bundle(path))
        return cls(_read_decisions(result_path), candidates)

    @property
    def rejected(self) -> set[str]:
        """Case ids the reviewer rejected; they must not be proposed again."""
        return {key for key, value in self._decisions.items() if value == REJECTED}

    def carried(self, node: str) -> list[Candidate]:
        """Confirmed candidates of one node, verbatim and stably ordered."""
        confirmed = sorted(key for key, value in self._decisions.items() if value == CONFIRMED)
        missing = [key for key in confirmed if key not in self._candidates]
        if missing:
            raise RuntimeError(f"confirmed candidates missing from the bundle: {missing}")
        return [
            self._candidates[key] for key in confirmed if self._candidates[key].case.node == node
        ]


def _read_decisions(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    decisions = raw.get("decisions", {}) if isinstance(raw, Mapping) else {}
    return {
        str(key): str(value) for key, value in decisions.items() if isinstance(value, str) and value
    }


def _read_bundle(path: Path) -> dict[str, Candidate]:
    if not path.exists():
        return {}
    result: dict[str, Candidate] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            item = Candidate.model_validate(json.loads(line))
            result[item.case.case_id] = item
    return result


__all__ = ["CONFIRMED", "REJECTED", "ReviewLedger"]
