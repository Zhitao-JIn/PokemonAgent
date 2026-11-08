"""Detect coarse judge candidates, terminal agreement, and exclusions."""

from __future__ import annotations

from collections import Counter

from .node_scan_models import Candidate, RunInput
from .node_scan_utils import _count_call, _make_candidate
from .node_trace import NodeCallPair, PairedRunTrace, RunTrace


def _terminal_agreement(pairs: PairedRunTrace, status: str, outcome: str) -> str:
    terminal = next(
        (
            pair.verdict.content.decision
            for pair in reversed(pairs.judge_calls)
            if pair.layer == "run" and pair.verdict and pair.verdict.content.decision
        ),
        None,
    )
    if terminal and status != "error" and outcome in {"pass", "fail"}:
        return "agree" if (terminal == "achieved") == (outcome == "pass") else "disagree"
    return "unknown"


def _scan_judge(
    spec: RunInput,
    run_id: str,
    outcome: str,
    status: str,
    trace: RunTrace,
    calls: list[NodeCallPair],
    counts: Counter[str],
    candidates: list[Candidate],
) -> None:
    """Count judge calls and keep only coarse achieved-on-failed-run candidates."""
    for pair in calls:
        _count_call(counts, "judge", pair, outcome, trace.events)
        if status == "error":
            counts[f"excluded|{pair.layer}"] += 1
        elif outcome == "fail" and pair.verdict and pair.verdict.content.decision == "achieved":
            counts[f"false|{pair.layer}"] += 1
            candidates.append(
                _make_candidate(
                    spec,
                    run_id,
                    outcome,
                    pair,
                    "false_achieved_coarse",
                    trace.events,
                    None,
                )
            )
