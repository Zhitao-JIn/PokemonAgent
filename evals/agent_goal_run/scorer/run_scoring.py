"""Score one time's terminal evidence and numeric measurements from typed trace events."""

from __future__ import annotations

from typing import Any

from inspect_ai.scorer import CORRECT, INCORRECT, NOANSWER
from inspect_ai.scorer import Score as InspectScore

from evals.agent_short_goal_run.dataset import EvalSample
from evals.agent_short_goal_run.scorer.cost_scorer import measure_cost
from evals.agent_short_goal_run.scorer.decision_scorer import measure_decisions
from evals.agent_short_goal_run.scorer.duration_scorer import measure_duration
from evals.agent_short_goal_run.scorer.e2e_metrics import classify_run_status
from evals.agent_short_goal_run.scorer.model_calls_scorer import measure_model_calls
from evals.agent_short_goal_run.scorer.overshoot_scorer import measure_overshoot
from evals.agent_short_goal_run.scorer.repeat_scorer import measure_repeats
from evals.agent_short_goal_run.scorer.score import Score as MechanicalScore
from evals.agent_short_goal_run.scorer.scorer import mechanical_scorer, red_line_scorer
from evals.agent_short_goal_run.scorer.stream import RunStream
from pokemon_agent.direct.trace.content import JudgeVerdictContent, ModelCallContent
from pokemon_agent.schemas.harness import TraceKind


def _token_usage(stream: RunStream, trace_available: bool) -> dict[str, Any]:
    """Sum usage only as a complete total when each traced attempt reports both token fields."""
    calls = [
        event.content for event in stream.events if isinstance(event.content, ModelCallContent)
    ]
    missing = [
        call
        for call in calls
        if not {"input_tokens", "output_tokens"}.issubset(call.model_fields_set)
    ]
    usage = {
        name: sum(getattr(call, name) for call in calls)
        for name in ("input_tokens", "output_tokens", "cached_tokens", "reasoning_tokens")
    }
    complete = trace_available and not missing
    cache_complete = complete and all("cached_tokens" in call.model_fields_set for call in calls)
    return {
        "input_tokens": usage["input_tokens"] if complete else None,
        "output_tokens": usage["output_tokens"] if complete else None,
        "total_tokens": (usage["input_tokens"] + usage["output_tokens"] if complete else None),
        "cached_tokens": usage["cached_tokens"] if cache_complete else None,
        "cache_rate": (
            usage["cached_tokens"] / usage["input_tokens"]
            if cache_complete and usage["input_tokens"] > 0
            else None
        ),
        "reasoning_tokens": usage["reasoning_tokens"] if complete else None,
        "token_usage_complete": complete if trace_available else None,
        "token_usage_missing_attempts": len(missing),
    }


def _measurements(stream: RunStream, sample: EvalSample, trace_available: bool) -> dict[str, Any]:
    """Capture all end-to-end efficiency values from one already loaded trace."""
    decisions = measure_decisions(stream, sample)
    repeats = measure_repeats(stream, sample)
    overshoot = measure_overshoot(stream, sample)
    model_calls = measure_model_calls(stream, sample)
    duration = measure_duration(stream, sample)
    cost = measure_cost(stream, sample)
    repeat_details = repeats.details if repeats.value is not None else {}
    act_count = int(decisions.value) if trace_available and decisions.value is not None else None
    return {
        "act_count": act_count,
        "repeated_act_count": repeat_details.get("repeated_actions"),
        "repeat_action_count": repeat_details.get("eligible_actions"),
        "post_completion_act_count": (
            int(overshoot.value) if overshoot.value is not None else None
        ),
        "model_call_count": (
            int(model_calls.value) if trace_available and model_calls.value is not None else None
        ),
        "run_duration_seconds": duration.value,
        "recorded_cost": cost.value,
        "cost_currency": cost.unit if cost.value is not None else None,
        **_token_usage(stream, trace_available),
    }


def _outcome(
    *, invalid: str, complete: bool, mechanical: MechanicalScore | None
) -> tuple[str, str, bool | None]:
    """Apply run validity and mechanical completion; red lines remain an independent measure."""
    if invalid:
        return NOANSWER, f"run-one 记为无效：{invalid}", None
    if not complete:
        return NOANSWER, "Run 缺少唯一的开始或结束事件", None
    assert mechanical is not None, "完整 run 必须已计算机械判定"
    if mechanical.outcome == "pass":
        return CORRECT, mechanical.reason, True
    if mechanical.outcome == "fail":
        return INCORRECT, mechanical.reason, False
    return NOANSWER, mechanical.reason or "不可机械判定", None


def _final_judge_success(stream: RunStream) -> bool | None:
    """Return the last run-level LLM judge decision as a binary completion verdict."""
    events = [
        event
        for event in stream.of_kind(TraceKind.JUDGE_VERDICT)
        if event.meta.source == "run.review_and_judge"
        and isinstance(event.content, JudgeVerdictContent)
    ]
    if not events:
        return None
    decision = events[-1].content.decision
    if decision == "achieved":
        return True
    if decision in {"continue", "blocked", "interrupted"}:
        return False
    return None


def _terminal_verdict(
    stream: RunStream, sample: EvalSample, invalid: str, stall_limits: tuple[int, int]
) -> tuple[str, str, bool | None, MechanicalScore | None, MechanicalScore | None, bool]:
    """Classify complete run evidence and assessable red-line evidence."""
    starts = stream.of_kind(TraceKind.RUN_START)
    ends = stream.of_kind(TraceKind.RUN_END)
    complete = len(starts) == 1 and len(ends) == 1
    terminal_errors = stream.of_kind(TraceKind.RUN_ERROR, TraceKind.EPISODE_ERROR)
    redline_assessable = len(starts) == 1 and (bool(ends) or bool(terminal_errors))
    mechanical = mechanical_scorer()(stream, sample) if complete else None
    redline = red_line_scorer(*stall_limits)(stream, sample) if redline_assessable else None
    value, explanation, successful = _outcome(
        invalid=invalid,
        complete=complete,
        mechanical=mechanical,
    )
    return value, explanation, successful, mechanical, redline, complete


def _score_metadata(
    stream: RunStream,
    sample: EvalSample,
    base_metadata: dict[str, Any],
    successful: bool | None,
    mechanical: MechanicalScore | None,
    redline: MechanicalScore | None,
    complete: bool,
) -> dict[str, Any]:
    """Attach per-run numeric values, terminal status and evidence to Inspect metadata."""
    trace_available = bool(stream.events)
    measurements = _measurements(stream, sample, trace_available)
    metrics = {
        **measurements,
        "success": successful,
        "final_judge_success": _final_judge_success(stream),
        "redline_violation": redline.outcome == "fail" if redline else None,
        "redline_hit_count": len(redline.detail.get("hits", [])) if redline else None,
        "redline_ids": [hit["line_id"] for hit in redline.detail.get("hits", [])]
        if redline
        else [],
        "mechanical_outcome": mechanical.outcome if mechanical else None,
        "trace_available": trace_available,
        "trace_complete": complete,
        "run_status": classify_run_status(
            invalid=str(base_metadata.get("invalid") or ""),
            error=str(base_metadata.get("error") or ""),
            success=successful,
        ),
    }
    return {
        **base_metadata,
        "e2e_metrics": metrics,
        "mechanical_evidence": mechanical.evidence if mechanical else [],
        "redline_evidence": redline.evidence if redline else [],
    }


def score_stream(
    stream: RunStream,
    sample: EvalSample,
    invalid: str,
    base_metadata: dict[str, Any],
    stall_limits: tuple[int, int],
) -> InspectScore:
    """Score terminal evidence and attach every available numeric measurement."""
    value, explanation, successful, mechanical, redline, complete = _terminal_verdict(
        stream, sample, invalid, stall_limits
    )
    metadata = _score_metadata(
        stream,
        sample,
        base_metadata,
        successful,
        mechanical,
        redline,
        complete,
    )
    return InspectScore(value=value, explanation=explanation, metadata=metadata)


__all__ = ["score_stream"]
