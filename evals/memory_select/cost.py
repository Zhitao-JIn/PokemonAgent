"""Read memlab's model ledger and summarize the cost of individual selections."""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from math import ceil
from pathlib import Path
from statistics import median

from pydantic import BaseModel, Field, JsonValue

CNY_PER_USD = 7.2


class Usage(BaseModel):
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost_usd: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class ModelTurn(BaseModel):
    run: str
    purpose: str
    model: str
    usage: Usage
    error: str | None = None


class ToolView(BaseModel):
    run: str
    command: str
    path: str
    is_error: bool


class SelectCost(BaseModel):
    task_id: str
    repeat_index: int
    latency_s: float
    turns: int | None
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None
    cost_cny: float | None
    source: str
    ledger_run: str | None = None


class Latency(BaseModel):
    cold_start_s: float | None
    p50_s: float | None
    p95_s: float | None
    max_s: float | None


class Totals(BaseModel):
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: float | None
    cost_cny: float | None


class CostSummary(BaseModel):
    selections: list[SelectCost]
    observed: Totals
    latency: Latency
    extrapolated_selects: int
    extrapolated: Totals
    extrapolation: str


def read_model_turns(path: Path) -> tuple[ModelTurn, ...]:
    """Read appended model records in file order. An empty ledger has no turns."""
    if not path.exists():
        return ()
    return tuple(
        ModelTurn.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    )


def read_views(path: Path) -> dict[str, list[ToolView]]:
    """Group view calls by memlab run in the order captured by the tool ledger."""
    views: defaultdict[str, list[ToolView]] = defaultdict(list)
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line:
                row = ToolView.model_validate_json(line)
                if row.command == "view":
                    views[row.run].append(row)
    return dict(views)


def measure_select(
    task_id: str,
    repeat_index: int,
    latency_s: float,
    turns: Sequence[ModelTurn],
    trace_usage: Mapping[str, JsonValue],
    *,
    prices_per_million: tuple[float, float],
) -> SelectCost:
    """Prefer ledger usage and estimate only when a cost field is absent."""
    if turns:
        return _measure_ledger(task_id, repeat_index, latency_s, turns, prices_per_million)
    if trace_usage:
        usage = Usage.model_validate(trace_usage)
        usd = usage.cost_usd
        source = "trace_usage"
        if usd is None:
            usd = _estimate([usage], prices_per_million)
            source = "trace_token_estimate"
        return SelectCost(
            task_id=task_id,
            repeat_index=repeat_index,
            latency_s=latency_s,
            turns=None,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cost_usd=usd,
            cost_cny=round(usd * CNY_PER_USD, 8),
            source=source,
        )
    return SelectCost(
        task_id=task_id,
        repeat_index=repeat_index,
        latency_s=latency_s,
        turns=None,
        input_tokens=None,
        output_tokens=None,
        cost_usd=None,
        cost_cny=None,
        source="no_usage",
    )


def _measure_ledger(
    task_id: str,
    repeat_index: int,
    latency_s: float,
    turns: Sequence[ModelTurn],
    prices_per_million: tuple[float, float],
) -> SelectCost:
    """Account for all turns, with estimate provenance for ledger rows missing USD."""
    inputs = sum(row.usage.input_tokens for row in turns)
    outputs = sum(row.usage.output_tokens for row in turns)
    known = sum(row.usage.cost_usd or 0 for row in turns)
    unpriced = [row.usage for row in turns if row.usage.cost_usd is None]
    estimate = _estimate(unpriced, prices_per_million)
    source = "ledger_with_token_estimate" if unpriced else "ledger"
    return SelectCost(
        task_id=task_id,
        repeat_index=repeat_index,
        latency_s=latency_s,
        turns=sum(row.error is None for row in turns),
        input_tokens=inputs,
        output_tokens=outputs,
        cost_usd=round(known + estimate, 8),
        cost_cny=round((known + estimate) * CNY_PER_USD, 8),
        source=source,
        ledger_run=turns[0].run,
    )


def _estimate(usage: Iterable[Usage], prices: tuple[float, float]) -> float:
    return sum(
        (row.input_tokens * prices[0] + row.output_tokens * prices[1]) / 1_000_000 for row in usage
    )


def _total(values: Iterable[int | float | None]) -> int | float | None:
    seen = [value for value in values if value is not None]
    return sum(seen) if seen else None


def summarize_cost(costs: Sequence[SelectCost], target: int) -> CostSummary:
    """Sum available usage and scale each measured per-select mean to the target."""
    latencies = sorted(row.latency_s for row in costs)
    warm_latencies = [row.latency_s for row in costs[1:]]
    latency = Latency(
        cold_start_s=costs[0].latency_s if costs else None,
        p50_s=median(warm_latencies) if warm_latencies else None,
        p95_s=latencies[ceil(0.95 * len(latencies)) - 1] if latencies else None,
        max_s=latencies[-1] if latencies else None,
    )
    summed = Totals(
        input_tokens=_total(row.input_tokens for row in costs),
        output_tokens=_total(row.output_tokens for row in costs),
        cost_usd=_total(row.cost_usd for row in costs),
        cost_cny=_total(row.cost_cny for row in costs),
    )
    inputs = [row.input_tokens for row in costs if row.input_tokens is not None]
    outputs = [row.output_tokens for row in costs if row.output_tokens is not None]
    dollars = [row.cost_usd for row in costs if row.cost_usd is not None]
    usd = sum(dollars) / len(dollars) * target if dollars else None
    return CostSummary(
        selections=list(costs),
        observed=summed,
        latency=latency,
        extrapolated_selects=target,
        extrapolated=Totals(
            input_tokens=round(sum(inputs) / len(inputs) * target) if inputs else None,
            output_tokens=round(sum(outputs) / len(outputs) * target) if outputs else None,
            cost_usd=usd,
            cost_cny=usd * CNY_PER_USD if usd is not None else None,
        ),
        extrapolation=(
            f"Target {target} selects times the mean of known usage. "
            f"Input tokens ({len(inputs)} selects), "
            f"output tokens ({len(outputs)}), and USD ({len(dollars)}). "
            "p50 omits the first select. Nearest-rank p95 and max use all selects."
        ),
    )
