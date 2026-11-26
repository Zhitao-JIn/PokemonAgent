"""Public contracts and pure evaluation functions for memory selection."""

from .calibration import solve_all, solve_empty, solve_out_of_scope, solve_reference
from .faults import FaultRemote, FaultScenario
from .report import ReportHeader, SelectionReport, build_report, compare_reports, header_differences
from .run import LiveSettings, SelectionRun, run_live, run_selections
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
from .sources import parse_sources
from .status import build_observation, classify_status
from .treatment import InvalidTreatment, tree_hash, verify_treatment, wiki_hash

__all__ = [
    "FaultCode",
    "FaultRemote",
    "FaultScenario",
    "InvalidTreatment",
    "Library",
    "LiveSettings",
    "NoteIdentity",
    "Observation",
    "ReportHeader",
    "RubricResult",
    "RunRecord",
    "ScoredSelection",
    "SelectReference",
    "SelectTask",
    "SelectionCost",
    "SelectionCounts",
    "SelectionLevel",
    "SelectionReport",
    "SelectionRun",
    "SelectionStatus",
    "SelectionSummary",
    "build_observation",
    "build_report",
    "classify_status",
    "compare_reports",
    "header_differences",
    "parse_sources",
    "run_live",
    "run_selections",
    "score_selection",
    "solve_all",
    "solve_empty",
    "solve_out_of_scope",
    "solve_reference",
    "summarize_results",
    "tree_hash",
    "verify_treatment",
    "wiki_hash",
]
