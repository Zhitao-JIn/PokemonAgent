"""Public contracts and pure evaluation functions for memory selection."""

from .calibration import solve_all, solve_empty, solve_out_of_scope, solve_reference
from .schemas import (
    FaultCode,
    Library,
    NoteIdentity,
    Observation,
    RubricResult,
    RunRecord,
    ScoredSelection,
    SelectionCost,
    SelectionCounts,
    SelectionLevel,
    SelectionStatus,
    SelectionSummary,
    SelectReference,
    SelectTask,
)
from .scorer import score_selection, summarize_results
from .status import build_observation, classify_status

__all__ = [
    "FaultCode",
    "Library",
    "NoteIdentity",
    "Observation",
    "RubricResult",
    "RunRecord",
    "ScoredSelection",
    "SelectReference",
    "SelectTask",
    "SelectionCost",
    "SelectionCounts",
    "SelectionLevel",
    "SelectionStatus",
    "SelectionSummary",
    "build_observation",
    "classify_status",
    "score_selection",
    "solve_all",
    "solve_empty",
    "solve_out_of_scope",
    "solve_reference",
    "summarize_results",
]
