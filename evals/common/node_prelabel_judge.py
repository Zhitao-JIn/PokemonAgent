"""Mechanically prelabel judge candidates with H1-H5 heuristics."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from evals.common.node_case import EvidenceQuote, JudgeLabel
from evals.common.node_prelabel_frames import _review_context
from evals.common.node_prelabel_judge_evidence import mechanical_quote
from evals.common.node_prelabel_judge_rules import (
    _earlier_lower_achieved,
    _hard_positive,
    _last_in_unit,
    _later_achieved,
    _no_progress_state_events,
    _no_progress_then_achieved,
    _previous_lower_achieved,
    _run_match,
    _run_mismatch,
    judge_needs_human,
)
from evals.common.node_prelabel_models import Candidate
from evals.common.node_prelabel_review import make_trace_candidate, trace_quote
from evals.common.node_scan_models import Attempt, RunInput
from evals.common.node_trace import NodeCallPair, RunTrace


def build_judge_candidates(
    spec: RunInput,
    run_id: str,
    attempt: Attempt,
    trace: RunTrace,
    calls: Sequence[NodeCallPair],
) -> list[Candidate]:
    """Return pending H1-H5 proposals, excluding runs without a mechanical outcome."""
    result: list[Candidate] = []
    pairs = list(calls)
    for pair in pairs:
        rules = detect_judge_rules(pair, pairs, attempt, trace)
        if not rules:
            continue
        rule = rules[0]
        candidate = _candidate(spec, run_id, attempt, trace, pair, pairs, rule)
        if candidate is not None:
            result.append(candidate)
    return result


def detect_judge_rules(
    pair: NodeCallPair,
    calls: Sequence[NodeCallPair],
    attempt: Attempt,
    trace: RunTrace,
) -> list[str]:
    """Return the highest-priority H1-H5 hit for one synthetic or baseline call."""
    if (
        attempt.run_status == "error"
        or attempt.mechanical_outcome not in {"pass", "fail"}
        or pair.verdict is None
        or pair.layer == "unknown"
    ):
        return []
    decision = pair.verdict.content.decision
    last = _last_in_unit(pair, calls)
    if decision == "achieved" and attempt.mechanical_outcome == "fail" and last:
        return ["H1"]
    if pair.layer == "run" and last:
        mismatch = _run_mismatch(decision, attempt.mechanical_outcome)
        if mismatch:
            return ["H2"]
    if decision == "continue" and _no_progress_then_achieved(pair, calls, trace):
        return ["H3"]
    if decision == "continue" and _hard_positive(pair, calls, attempt):
        return ["H4"]
    if decision == "continue" and _hard_positive(pair, calls, attempt, adjacent=False):
        return ["H4b"]
    if pair.layer == "run" and last and _run_match(decision, attempt.mechanical_outcome):
        return ["H5"]
    return []


def error_type(candidate: Candidate) -> str:
    """Return the judge error category, or empty text for a choose case."""
    return str(getattr(candidate.case.label, "error_type", ""))


def _candidate(
    spec: RunInput,
    run_id: str,
    attempt: Attempt,
    trace: RunTrace,
    pair: NodeCallPair,
    calls: Sequence[NodeCallPair],
    rule: str,
) -> Candidate | None:
    decision = pair.verdict.content.decision if pair.verdict else None
    label, needs_human, basis = _label(rule, decision, attempt, pair.layer)
    evidence = _evidence(rule, pair, calls, attempt, trace)
    if not evidence:
        return None
    notes = _review_context(pair, trace)
    notes.append(f"target_criterion:{basis}")
    notes.append(f"heuristic:{rule}; {basis}")
    return make_trace_candidate(
        spec,
        run_id,
        pair,
        trace,
        label,
        rule,
        evidence,
        needs_human_check=needs_human,
        notes=notes,
    )


def _label(
    rule: str, decision: str | None, attempt: Attempt, layer: str
) -> tuple[JudgeLabel, bool, str]:
    outcome = str(attempt.mechanical_outcome)
    needs_human = judge_needs_human(rule, layer)
    if rule in {"H1", "H2"}:
        return _mismatch_label(outcome, needs_human_check=needs_human)
    if rule == "H3":
        return _review_label(
            "achieved",
            "missed_achieved",
            "Two later actions left the observed state unchanged before the same unit was "
            "judged achieved.",
            "same-unit later achieved after repeated unchanged states",
            needs_human,
        )
    if rule in {"H4", "H4b"}:
        return _review_label(
            "continue",
            "hard_positive",
            _hard_positive_basis(rule),
            f"{rule}; child achieved does not by itself complete the parent goal",
            needs_human,
        )
    return _correct_label(decision, outcome, needs_human)


def _hard_positive_basis(rule: str) -> str:
    if rule == "H4":
        return "A lower-level unit was just achieved, while the full run later passed."
    return "A lower-level unit was achieved earlier, while the full run later passed."


def _mismatch_label(outcome: str, *, needs_human_check: bool) -> tuple[JudgeLabel, bool, str]:
    expected: Literal["achieved", "continue", "blocked"] = (
        "continue" if outcome == "fail" else "achieved"
    )
    error_type: Literal["false_achieved", "missed_achieved", "hard_positive", "correct"] = (
        "false_achieved" if expected == "continue" else "missed_achieved"
    )
    basis = (
        f"The run's mechanical outcome is {outcome}; "
        "the terminal unit decision does not satisfy it."
    )
    return _review_label(
        expected, error_type, basis, f"mechanical run outcome={outcome}", needs_human_check
    )


def _review_label(
    expected: Literal["achieved", "continue", "blocked"],
    error_type: Literal["false_achieved", "missed_achieved", "hard_positive", "correct"],
    basis: str,
    note: str,
    needs_human_check: bool = True,
) -> tuple[JudgeLabel, bool, str]:
    return (
        JudgeLabel(expected_decision=expected, error_type=error_type, basis=basis),
        needs_human_check,
        note,
    )


def _correct_label(
    decision: str | None, outcome: str, needs_human_check: bool
) -> tuple[JudgeLabel, bool, str]:
    expected = decision if decision in {"achieved", "continue", "blocked"} else "continue"
    return _review_label(
        expected,
        "correct",
        f"Terminal judge decision agrees with mechanical run outcome={outcome}.",
        f"mechanical run outcome={outcome}",
        needs_human_check,
    )


def _evidence(
    rule: str,
    pair: NodeCallPair,
    calls: Sequence[NodeCallPair],
    attempt: Attempt,
    trace: RunTrace,
) -> list[EvidenceQuote]:
    result = [
        EvidenceQuote(
            field="judge_call.content.raw",
            quote=trace_quote(pair.call, "raw"),
            phase="post_call",
        )
    ]
    result.append(mechanical_quote(attempt))
    if rule == "H3":
        later = _later_achieved(pair, calls)
        if later is not None:
            result.append(
                EvidenceQuote(
                    field="later_judge_call.content.raw",
                    quote=trace_quote(later.call, "raw"),
                    phase="post_call",
                )
            )
        for index, state in enumerate(_no_progress_state_events(pair, calls, trace), start=1):
            result.append(
                EvidenceQuote(
                    field=f"write_act_memory.content.after.unchanged_{index}",
                    quote=trace_quote(state, "after"),
                    phase="post_call",
                )
            )
    if rule in {"H4", "H4b"}:
        lower = (
            _previous_lower_achieved(pair, calls)
            if rule == "H4"
            else _earlier_lower_achieved(pair, calls)
        )
        if lower is not None:
            result.append(
                EvidenceQuote(
                    field="lower_unit_judge_call.content.raw",
                    quote=trace_quote(lower.call, "raw"),
                    phase="post_call",
                )
            )
    return result


__all__ = ["build_judge_candidates", "detect_judge_rules", "error_type"]
