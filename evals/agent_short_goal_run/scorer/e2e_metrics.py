"""Aggregate the end-to-end outcomes and efficiencies recorded in scorer metadata."""

from __future__ import annotations

import math

from inspect_ai.scorer import Metric, SampleScore, metric

from .e2e_cost_metrics import cost_measured_runs, cost_per_success

_MetricValue = bool | int | float | str | None


def _records(scores: list[SampleScore]) -> list[dict[str, _MetricValue]]:
    """Return the per-run measurement payloads attached by `e2e_scorer`."""
    records: list[dict[str, _MetricValue]] = []
    for item in scores:
        score = getattr(item, "score", item)
        metadata = getattr(score, "metadata", None) or {}
        measurement = metadata.get("e2e_metrics")
        if isinstance(measurement, dict):
            records.append(
                {
                    **measurement,
                    "_sample_id": metadata.get("sample_id"),
                    "_epoch": metadata.get("epoch"),
                    "_expected_k": metadata.get("k"),
                    "_expected_sample_ids": metadata.get("sample_ids"),
                }
            )
    return records


def _sample_attempts(scores: list[SampleScore]) -> tuple[int, dict[str, list[bool]]]:
    """Group epochs by sample; missing, failed, and unknown runs are non-passes."""
    records = _records(scores)
    k_values = {
        value
        for record in records
        if isinstance((value := record.get("_expected_k")), int) and not isinstance(value, bool)
    }
    assert len(k_values) <= 1, f"mixed k values in one eval: {sorted(k_values)}"
    k = next(iter(k_values)) if len(k_values) == 1 else 1
    assert k >= 1, "pass@k requires at least one attempt"
    configured_ids = next(
        (
            record.get("_expected_sample_ids")
            for record in records
            if isinstance(record.get("_expected_sample_ids"), list)
        ),
        [],
    )
    expected_ids = configured_ids or sorted(
        {
            str(record["_sample_id"])
            for record in records
            if isinstance(record.get("_sample_id"), str)
        }
    )
    attempts = {sample_id: [False] * k for sample_id in expected_ids}
    seen: dict[str, set[int]] = {sample_id: set() for sample_id in expected_ids}
    for record in records:
        sample_id = record.get("_sample_id")
        epoch = record.get("_epoch")
        if sample_id not in attempts or not isinstance(epoch, int) or isinstance(epoch, bool):
            continue
        if not 1 <= epoch <= k or epoch in seen[sample_id]:
            continue
        seen[sample_id].add(epoch)
        attempts[sample_id][epoch - 1] = record.get("success") is True
    return k, attempts


@metric(scores="unreduced")
def pass_at_k_rate() -> Metric:
    """Macro-average tasks with at least one successful run among k epochs."""

    def compute(scores: list[SampleScore]) -> float:
        _, attempts = _sample_attempts(scores)
        return (
            sum(any(values) for values in attempts.values()) / len(attempts)
            if attempts
            else float("nan")
        )

    return compute


@metric(scores="unreduced")
def pass_at_k_tasks() -> Metric:
    """Count tasks with at least one successful run among k epochs."""

    def compute(scores: list[SampleScore]) -> float:
        _, attempts = _sample_attempts(scores)
        return float(sum(any(values) for values in attempts.values()))

    return compute


@metric(scores="unreduced")
def replicate_coverage_rate() -> Metric:
    """Fraction of expected sample/epoch runs with a scorer result."""

    def compute(scores: list[SampleScore]) -> float:
        k, attempts = _sample_attempts(scores)
        expected_runs = len(attempts) * k
        if not expected_runs:
            return float("nan")
        observed_epochs = {
            (record.get("_sample_id"), record.get("_epoch"))
            for record in _records(scores)
            if record.get("_sample_id") in attempts
            and isinstance(record.get("_epoch"), int)
            and not isinstance(record.get("_epoch"), bool)
            and 1 <= int(record["_epoch"]) <= k
        }
        return len(observed_epochs) / expected_runs

    return compute


@metric(scores="unreduced")
def replicate_count() -> Metric:
    """Configured number of independent attempts per task."""

    def compute(scores: list[SampleScore]) -> float:
        k, _ = _sample_attempts(scores)
        return float(k)

    return compute


def _numbers(scores: list[SampleScore], key: str) -> list[float]:
    """Select finite numeric per-run values; booleans and unknowns are not measurements."""
    values = [record.get(key) for record in _records(scores)]
    return [
        float(value)
        for value in values
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    ]


def _mean(scores: list[SampleScore], key: str) -> float:
    values = _numbers(scores, key)
    return sum(values) / len(values) if values else float("nan")


def _count(scores: list[SampleScore], key: str) -> float:
    return float(len(_numbers(scores, key)))


def _ratio(scores: list[SampleScore], numerator_key: str, denominator_key: str) -> float:
    records = _records(scores)
    numerator = sum(
        int(record[numerator_key])
        for record in records
        if isinstance(record.get(numerator_key), (int, float))
        and not isinstance(record.get(numerator_key), bool)
    )
    denominator = sum(
        int(record[denominator_key])
        for record in records
        if isinstance(record.get(denominator_key), (int, float))
        and not isinstance(record.get(denominator_key), bool)
    )
    return numerator / denominator if denominator else float("nan")


@metric(scores="unreduced")
def end_to_end_evaluable_runs() -> Metric:
    """Number of runs with a pass or fail outcome, excluding unknown runs."""

    def compute(scores: list[SampleScore]) -> float:
        return float(sum(isinstance(record.get("success"), bool) for record in _records(scores)))

    return compute


@metric(scores="unreduced")
def end_to_end_unjudgeable_runs() -> Metric:
    """Number of runs whose outcome could not be established."""

    def compute(scores: list[SampleScore]) -> float:
        return float(sum(record.get("success") is None for record in _records(scores)))

    return compute


@metric(scores="unreduced")
def redline_violation_rate() -> Metric:
    """Runs with at least one red-line hit divided by runs with an assessable termination."""

    def compute(scores: list[SampleScore]) -> float:
        values = [record.get("redline_violation") for record in _records(scores)]
        known = [value for value in values if isinstance(value, bool)]
        return sum(known) / len(known) if known else float("nan")

    return compute


@metric(scores="unreduced")
def redline_evaluable_runs() -> Metric:
    """Number of runs with enough terminal evidence to evaluate red lines."""

    def compute(scores: list[SampleScore]) -> float:
        return float(
            sum(isinstance(record.get("redline_violation"), bool) for record in _records(scores))
        )

    return compute


@metric(scores="unreduced")
def redline_violation_runs() -> Metric:
    """Number of assessable runs with one or more red-line hits."""

    def compute(scores: list[SampleScore]) -> float:
        return float(sum(record.get("redline_violation") is True for record in _records(scores)))

    return compute


@metric(scores="unreduced")
def redline_violation_count() -> Metric:
    """Total red-line identifiers hit across assessable runs."""

    def compute(scores: list[SampleScore]) -> float:
        return float(
            sum(
                _numbers_for_record(record, "redline_hit_count")
                for record in _records(scores)
                if record.get("redline_violation") is not None
            )
        )

    return compute


@metric(scores="unreduced")
def mean_act_count() -> Metric:
    """Mean actual `act_call` count per run with trace evidence."""
    return lambda scores: _mean(scores, "act_count")


@metric(scores="unreduced")
def act_count_measured_runs() -> Metric:
    """Number of runs with an observed `act_call` count, including measured zero."""
    return lambda scores: _count(scores, "act_count")


@metric(scores="unreduced")
def ineffective_repeat_rate() -> Metric:
    """Pool repeated no-effect acts over all eligible act observations."""
    return lambda scores: _ratio(scores, "repeated_act_count", "repeat_action_count")


@metric(scores="unreduced")
def repeated_act_count() -> Metric:
    """Total repeated no-effect acts in runs with an assessable repeat denominator."""
    return lambda scores: sum(
        _numbers_for_record(record, "repeated_act_count")
        for record in _records(scores)
        if record.get("repeat_action_count") is not None
    )


def _numbers_for_record(record: dict[str, _MetricValue], key: str) -> int:
    value = record.get(key)
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


@metric(scores="unreduced")
def repeat_rate_action_count() -> Metric:
    """Total actions with complete boundaries included in the pooled repeat rate."""
    return lambda scores: sum(
        _numbers_for_record(record, "repeat_action_count")
        for record in _records(scores)
        if record.get("repeat_action_count") is not None
    )


@metric(scores="unreduced")
def repeat_rate_measured_runs() -> Metric:
    """Number of runs with before/after evidence for the repeated-act calculation."""
    return lambda scores: float(
        sum(record.get("repeat_action_count") is not None for record in _records(scores))
    )


@metric(scores="unreduced")
def mean_post_completion_act_count() -> Metric:
    """Mean acts after first factual completion, among runs where completion was observed."""
    return lambda scores: _mean(scores, "post_completion_act_count")


@metric(scores="unreduced")
def post_completion_measured_runs() -> Metric:
    """Number of runs where a factual completion point was observed."""
    return lambda scores: _count(scores, "post_completion_act_count")


@metric(scores="unreduced")
def mean_model_calls() -> Metric:
    """Mean traced model attempts per run, including failed attempts and retries."""
    return lambda scores: _mean(scores, "model_call_count")


@metric(scores="unreduced")
def model_call_measured_runs() -> Metric:
    """Number of runs with a trace-backed model-attempt count."""
    return lambda scores: _count(scores, "model_call_count")


@metric(scores="unreduced")
def mean_input_tokens() -> Metric:
    """Mean input tokens over runs whose every model attempt reports usage."""
    return lambda scores: _mean(scores, "input_tokens")


@metric(scores="unreduced")
def mean_output_tokens() -> Metric:
    """Mean output tokens over runs whose every model attempt reports usage."""
    return lambda scores: _mean(scores, "output_tokens")


@metric(scores="unreduced")
def mean_total_tokens() -> Metric:
    """Mean input plus output tokens per run; cached tokens are included in input once."""
    return lambda scores: _mean(scores, "total_tokens")


@metric(scores="unreduced")
def token_usage_measured_runs() -> Metric:
    """Number of runs with complete token usage for every traced model attempt."""
    return lambda scores: _count(scores, "total_tokens")


@metric(scores="unreduced")
def token_usage_incomplete_runs() -> Metric:
    """Number of traces with at least one model attempt missing input/output usage."""
    return lambda scores: float(
        sum(record.get("token_usage_complete") is False for record in _records(scores))
    )


@metric(scores="unreduced")
def token_usage_missing_attempts() -> Metric:
    """Total model attempts without both input and output token usage fields."""
    return lambda scores: sum(
        _numbers_for_record(record, "token_usage_missing_attempts") for record in _records(scores)
    )


@metric(scores="unreduced")
def mean_run_duration_seconds() -> Metric:
    """Mean wall time between a unique run start and run end."""
    return lambda scores: _mean(scores, "run_duration_seconds")


@metric(scores="unreduced")
def duration_measured_runs() -> Metric:
    """Number of runs with unambiguous start and end events."""
    return lambda scores: _count(scores, "run_duration_seconds")


__all__ = [
    "act_count_measured_runs",
    "cost_measured_runs",
    "cost_per_success",
    "duration_measured_runs",
    "end_to_end_evaluable_runs",
    "end_to_end_unjudgeable_runs",
    "ineffective_repeat_rate",
    "mean_act_count",
    "mean_input_tokens",
    "mean_model_calls",
    "mean_output_tokens",
    "mean_post_completion_act_count",
    "mean_run_duration_seconds",
    "mean_total_tokens",
    "model_call_measured_runs",
    "pass_at_k_rate",
    "pass_at_k_tasks",
    "post_completion_measured_runs",
    "replicate_count",
    "replicate_coverage_rate",
    "redline_evaluable_runs",
    "redline_violation_count",
    "redline_violation_rate",
    "redline_violation_runs",
    "repeat_rate_action_count",
    "repeat_rate_measured_runs",
    "repeated_act_count",
    "token_usage_incomplete_runs",
    "token_usage_missing_attempts",
    "token_usage_measured_runs",
]
