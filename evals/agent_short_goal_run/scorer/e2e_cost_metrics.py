"""Aggregate explicit model charges for end-to-end runs."""

from __future__ import annotations

from inspect_ai.scorer import Metric, SampleScore, metric

_MetricValue = bool | int | float | None


def _records(scores: list[SampleScore]) -> list[dict[str, _MetricValue]]:
    """Return end-to-end measurement payloads from either Inspect score container shape."""
    records: list[dict[str, _MetricValue]] = []
    for item in scores:
        score = getattr(item, "score", item)
        metadata = getattr(score, "metadata", None) or {}
        measurement = metadata.get("e2e_metrics")
        if isinstance(measurement, dict):
            records.append(measurement)
    return records


@metric(scores="unreduced")
def cost_per_success() -> Metric:
    """Sum explicit recorded charges per success; missing charges stay unknown."""

    def compute(scores: list[SampleScore]) -> float:
        records = [record for record in _records(scores) if record.get("trace_available") is True]
        if not records or any(record.get("recorded_cost") is None for record in records):
            return float("nan")
        currencies = {record.get("cost_currency") for record in records}
        successes = sum(record.get("success") is True for record in records)
        if len(currencies) != 1 or None in currencies or not successes:
            return float("nan")
        return sum(float(record["recorded_cost"]) for record in records) / successes

    return compute


@metric(scores="unreduced")
def cost_measured_runs() -> Metric:
    """Number of traces with complete explicit charges in one currency."""

    def compute(scores: list[SampleScore]) -> float:
        return float(
            sum(
                isinstance(record.get("recorded_cost"), (int, float)) for record in _records(scores)
            )
        )

    return compute


__all__ = ["cost_measured_runs", "cost_per_success"]
