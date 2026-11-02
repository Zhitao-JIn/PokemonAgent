"""Single-pass Inspect scorer for end-to-end success and run efficiency."""

from __future__ import annotations

from typing import Any

from inspect_ai.scorer import (
    CORRECT,
    INCORRECT,
    NOANSWER,
    Scorer,
    Target,
    scorer,
)
from inspect_ai.scorer import Score as InspectScore
from inspect_ai.solver import TaskState
from inspect_ai.util import store_as

from evals.agent_short_goal_run.dataset import EvalSample
from evals.agent_short_goal_run.scorer.e2e_metrics import (
    act_count_measured_runs,
    cost_measured_runs,
    cost_per_success,
    duration_measured_runs,
    end_to_end_evaluable_runs,
    end_to_end_unjudgeable_runs,
    expected_run_count,
    expected_task_count,
    final_judge_mechanical_agreement_rate,
    final_judge_mechanical_agreement_runs,
    final_judge_mechanical_comparable_runs,
    final_judge_mechanical_coverage_rate,
    final_judge_mechanical_unavailable_runs,
    ineffective_repeat_rate,
    mean_act_count,
    mean_cache_rate,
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
    pass_k_rate,
    pass_k_tasks,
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
    task_macro_mean_cache_rate,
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
from evals.agent_short_goal_run.scorer.run_scoring import score_stream
from evals.agent_short_goal_run.scorer.stream import RunStream
from evals.agent_short_goal_run.solver.record import TaskRunBundle


def _score_attempts(
    sample: EvalSample,
    bundle: TaskRunBundle,
    sample_ids: list[str],
    stall_limits: tuple[int, int],
) -> list[dict[str, Any]]:
    """Score each already collected time and retain its report evidence."""
    attempts: list[dict[str, Any]] = []
    for attempt in sorted(bundle.attempts, key=lambda item: item.time_index):
        stream = RunStream.from_trace_events(attempt.trace_events, attempt.run_id, "main")
        base_metadata = {
            "run_id": attempt.run_id,
            "sample_id": bundle.sample_id,
            "epoch": attempt.time_index,
            "time_index": attempt.time_index,
            "k": bundle.times,
            "sample_ids": sample_ids,
            "branch": "main",
            "work_dir": attempt.work_dir,
            "invalid": attempt.invalid,
            "error": attempt.error or attempt.evidence_error,
        }
        run_score = score_stream(stream, sample, attempt.invalid, base_metadata, stall_limits)
        attempts.append(
            {
                "time_index": attempt.time_index,
                "run_id": attempt.run_id,
                "work_dir": attempt.work_dir,
                "e2e_metrics": (run_score.metadata or {}).get("e2e_metrics", {}),
                "mechanical_evidence": (run_score.metadata or {}).get("mechanical_evidence", []),
                "redline_evidence": (run_score.metadata or {}).get("redline_evidence", []),
            }
        )
    return attempts


def _task_result(
    state: TaskState,
    sample_id: str,
    bundle: TaskRunBundle,
    attempts: list[dict[str, Any]],
    sample_ids: list[str],
) -> InspectScore:
    """Aggregate pass@k while keeping red-line and run-state evidence separate."""
    metrics = [item["e2e_metrics"] for item in attempts]
    passed = any(item.get("success") is True and item.get("run_status") == "ok" for item in metrics)
    failed = any(
        item.get("success") is False or item.get("run_status") in {"error", "timeout"}
        for item in metrics
    )
    value = CORRECT if passed else INCORRECT if failed else NOANSWER
    explanation = (
        f"{sum(item.get('success') is True for item in metrics)}/{bundle.times} time 机械成功"
    )
    return InspectScore(
        value=value,
        explanation=explanation,
        metadata={
            "sample_id": sample_id,
            "times": bundle.times,
            "baseline_epoch": state.metadata.get("baseline_epoch", 1),
            "sample_ids": sample_ids,
            "attempts": attempts,
            "success": passed,
        },
    )


@scorer(
    metrics=[
        end_to_end_evaluable_runs(),
        end_to_end_unjudgeable_runs(),
        final_judge_mechanical_agreement_rate(),
        final_judge_mechanical_agreement_runs(),
        final_judge_mechanical_comparable_runs(),
        final_judge_mechanical_coverage_rate(),
        final_judge_mechanical_unavailable_runs(),
        pass_at_k_rate(),
        pass_at_k_tasks(),
        pass_k_rate(),
        pass_k_tasks(),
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
        mean_cache_rate(),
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
        task_macro_mean_cache_rate(),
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
    sample_ids: list[str] | None = None,
) -> Scorer:
    """Score all task times from the solver bundle without reading run artifacts.

    Mechanical outcome, red-line evidence, and measurements are computed from typed events already
    collected in `TaskRunBundle`. Missing measurements stay unavailable instead of becoming zero.
    """

    expected_sample_ids = sample_ids or []

    async def score(state: TaskState, target: Target) -> InspectScore:
        del target
        sample_id = str(state.metadata["sample_id"])
        sample = EvalSample.model_validate(state.metadata["eval_sample"])
        bundle = store_as(TaskRunBundle)
        assert bundle.sample_id == sample_id, "solver bundle must belong to the current task"
        assert len(bundle.attempts) == bundle.times, (
            "solver must return one result per configured time"
        )
        time_indices = sorted(attempt.time_index for attempt in bundle.attempts)
        assert time_indices == list(range(1, bundle.times + 1)), (
            "solver bundle must contain every configured time index exactly once"
        )
        attempts = _score_attempts(sample, bundle, expected_sample_ids, stall_limits)
        return _task_result(state, sample_id, bundle, attempts, expected_sample_ids)

    return score


__all__ = ["e2e_scorer"]
