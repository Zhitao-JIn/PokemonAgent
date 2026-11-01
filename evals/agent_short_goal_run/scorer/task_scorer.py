"""Single-pass Inspect scorer for end-to-end success and run efficiency."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from inspect_ai.scorer import (
    CORRECT,
    INCORRECT,
    NOANSWER,
    Scorer,
    Target,
    scorer,
)
from inspect_ai.scorer import (
    Score as InspectScore,
)
from inspect_ai.solver import TaskState
from inspect_ai.util import store_as

from evals.agent_short_goal_run.dataset import EvalSample
from evals.agent_short_goal_run.dataset import load as load_samples
from evals.agent_short_goal_run.scorer.cost_scorer import measure_cost
from evals.agent_short_goal_run.scorer.decision_scorer import measure_decisions
from evals.agent_short_goal_run.scorer.duration_scorer import measure_duration
from evals.agent_short_goal_run.scorer.e2e_metrics import (
    act_count_measured_runs,
    classify_run_status,
    cost_measured_runs,
    cost_per_success,
    duration_measured_runs,
    end_to_end_evaluable_runs,
    end_to_end_unjudgeable_runs,
    expected_run_count,
    expected_task_count,
    ineffective_repeat_rate,
    mean_act_count,
    mean_input_tokens,
    mean_model_calls,
    mean_output_tokens,
    mean_post_completion_act_count,
    mean_recorded_cost,
    mean_run_duration_seconds,
    mean_total_tokens,
    model_call_measured_runs,
    pass_at_k_rate,
    pass_at_k_tasks,
    post_completion_measured_runs,
    redline_assessable_task_count,
    redline_evaluable_runs,
    redline_violation_count,
    redline_violation_rate,
    redline_violation_runs,
    redline_violation_task_count,
    repeat_rate_action_count,
    repeat_rate_measured_runs,
    repeated_act_count,
    replicate_count,
    replicate_coverage_rate,
    scored_run_count,
    status_error_runs,
    status_invalid_runs,
    status_timeout_runs,
    status_unknown_runs,
    task_macro_mean_act_count,
    task_macro_mean_input_tokens,
    task_macro_mean_model_calls,
    task_macro_mean_output_tokens,
    task_macro_mean_post_completion_act_count,
    task_macro_mean_recorded_cost,
    task_macro_mean_run_duration_seconds,
    task_macro_mean_total_tokens,
    token_usage_incomplete_runs,
    token_usage_measured_runs,
    token_usage_missing_attempts,
)
from evals.agent_short_goal_run.scorer.model_calls_scorer import measure_model_calls
from evals.agent_short_goal_run.scorer.overshoot_scorer import measure_overshoot
from evals.agent_short_goal_run.scorer.repeat_scorer import measure_repeats
from evals.agent_short_goal_run.scorer.score import Score as MechanicalScore
from evals.agent_short_goal_run.scorer.scorer import mechanical_scorer, red_line_scorer
from evals.agent_short_goal_run.scorer.stream import RunStream
from evals.agent_short_goal_run.solver.record import AgentRunRecord
from pokemon_agent.direct.trace.content import ModelCallContent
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
    return {
        "input_tokens": usage["input_tokens"] if complete else None,
        "output_tokens": usage["output_tokens"] if complete else None,
        "total_tokens": (usage["input_tokens"] + usage["output_tokens"] if complete else None),
        "cached_tokens": usage["cached_tokens"] if complete else None,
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
    *,
    invalid: str,
    complete: bool,
    redline_violation: bool | None,
    mechanical: MechanicalScore | None,
) -> tuple[str, str, bool | None]:
    """Apply run validity, red-line precedence and then the mechanical completion verdict."""
    if invalid:
        return NOANSWER, f"run-one 记为无效：{invalid}", None
    if not complete:
        return NOANSWER, "Run 缺少唯一的开始或结束事件", None
    assert mechanical is not None, "完整 run 必须已计算机械判定"
    if redline_violation:
        return INCORRECT, "运行命中红线", False
    if mechanical.outcome == "pass":
        return CORRECT, mechanical.reason, True
    if mechanical.outcome == "fail":
        return INCORRECT, mechanical.reason, False
    return NOANSWER, mechanical.reason or "不可机械判定", None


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
    redline_violation = redline.outcome == "fail" if redline is not None else None
    value, explanation, successful = _outcome(
        invalid=invalid,
        complete=complete,
        redline_violation=redline_violation,
        mechanical=mechanical,
    )
    return value, explanation, successful, mechanical, redline, complete


def _score_metadata(
    stream: RunStream,
    sample: EvalSample,
    base_metadata: dict[str, Any],
    successful: bool | None,
    redline_violation: bool | None,
    mechanical: MechanicalScore | None,
    redline: MechanicalScore | None,
    complete: bool,
) -> dict[str, Any]:
    """Attach per-run metric values and trace evidence to the Inspect Score."""
    trace_available = bool(stream.events)
    measurements = _measurements(stream, sample, trace_available)
    metrics = {
        **measurements,
        "success": successful,
        "redline_violation": redline_violation,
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
    metadata = {
        **base_metadata,
        "e2e_metrics": metrics,
        "mechanical_evidence": mechanical.evidence if mechanical else [],
        "redline_evidence": redline.evidence if redline else [],
    }
    return metadata


def _score_stream(
    stream: RunStream,
    sample: EvalSample,
    invalid: str,
    base_metadata: dict[str, Any],
    stall_limits: tuple[int, int],
) -> InspectScore:
    """Score terminal evidence and attach every available efficiency measurement."""
    value, explanation, successful, mechanical, redline, complete = _terminal_verdict(
        stream, sample, invalid, stall_limits
    )
    metadata = _score_metadata(
        stream,
        sample,
        base_metadata,
        successful,
        redline.outcome == "fail" if redline is not None else None,
        mechanical,
        redline,
        complete,
    )
    return InspectScore(value=value, explanation=explanation, metadata=metadata)


@scorer(
    metrics=[
        end_to_end_evaluable_runs(),
        end_to_end_unjudgeable_runs(),
        pass_at_k_rate(),
        pass_at_k_tasks(),
        replicate_count(),
        replicate_coverage_rate(),
        redline_violation_rate(),
        redline_violation_runs(),
        redline_violation_count(),
        redline_evaluable_runs(),
        mean_act_count(),
        act_count_measured_runs(),
        ineffective_repeat_rate(),
        repeated_act_count(),
        repeat_rate_action_count(),
        repeat_rate_measured_runs(),
        mean_post_completion_act_count(),
        post_completion_measured_runs(),
        mean_model_calls(),
        model_call_measured_runs(),
        mean_input_tokens(),
        mean_output_tokens(),
        mean_total_tokens(),
        token_usage_measured_runs(),
        token_usage_incomplete_runs(),
        token_usage_missing_attempts(),
        mean_run_duration_seconds(),
        duration_measured_runs(),
        cost_per_success(),
        cost_measured_runs(),
        scored_run_count(),
        expected_task_count(),
        expected_run_count(),
        status_timeout_runs(),
        status_error_runs(),
        status_invalid_runs(),
        status_unknown_runs(),
        redline_violation_task_count(),
        redline_assessable_task_count(),
        task_macro_mean_act_count(),
        task_macro_mean_post_completion_act_count(),
        task_macro_mean_model_calls(),
        task_macro_mean_input_tokens(),
        task_macro_mean_output_tokens(),
        task_macro_mean_total_tokens(),
        task_macro_mean_run_duration_seconds(),
        mean_recorded_cost(),
        task_macro_mean_recorded_cost(),
    ]
)
def e2e_scorer(
    *,
    stall_limits: tuple[int, int],
    trace_backend: str = "local",
    sample_ids: list[str] | None = None,
) -> Scorer:
    """Score one run and expose all end-to-end metrics from a single trace read.

    Mechanical success and red-line violation require a valid run boundary. Observed action,
    model-call and token usage remains in metadata for partial runs when a trace exists. Missing
    token or cost evidence stays unavailable instead of becoming a zero or inferred amount.
    """

    expected_sample_ids = sample_ids or []

    async def score(state: TaskState, target: Target) -> InspectScore:
        del target
        k = int(state.metadata["k"])
        assert k >= 1, "e2e_scorer k must be at least one"
        sample_id = str(state.metadata["sample_id"])
        epoch = int(state.epoch)
        sample = next(
            item
            for item in load_samples(str(state.metadata["dataset_version"]))
            if item.sample_id == sample_id
        )
        record = store_as(AgentRunRecord)
        work_dir = Path(record.work_dir) if record.work_dir else None
        trace_root = work_dir / "trace" if work_dir else None
        base_metadata: dict[str, Any] = {
            "run_id": record.run_id,
            "sample_id": sample_id,
            "epoch": epoch,
            "k": k,
            "sample_ids": expected_sample_ids,
            "branch": record.branch,
            "trace_root": str(trace_root) if trace_root else "",
            "invalid": record.invalid,
            "error": record.error,
        }
        if trace_root is None or not trace_root.is_dir():
            status = classify_run_status(invalid=record.invalid, error=record.error, success=None)
            metadata = {
                **base_metadata,
                "e2e_metrics": {"success": None, "run_status": status},
            }
            return InspectScore(value=NOANSWER, explanation="run trace 不存在", metadata=metadata)

        stream = RunStream.load(
            trace_root, record.run_id, branch=record.branch or None, backend=trace_backend
        )
        return _score_stream(stream, sample, record.invalid, base_metadata, stall_limits)

    return score


__all__ = ["e2e_scorer"]
