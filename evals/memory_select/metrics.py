"""Compute retrieval metrics from the ordered selections of one repetition."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from math import ceil
from typing import TYPE_CHECKING

from .metrics_schemas import HubSet, MetricCase, MetricMeans, MetricsSummary, TaskMetrics
from .schemas import Observation, RunRecord, ScopeBounds, SelectionLevel, SelectReference
from .sources import source_key

if TYPE_CHECKING:
    from .verify_dataset import DatasetCase


def _top_keys(observation: Observation, k: int) -> list[str]:
    """Keep the first k client-selected keys in rank order; fault selections are unusable."""
    if k < 1:
        raise ValueError("k must be positive")
    return [] if observation.status == "fault" else observation.selected_keys[:k]


def _cover(key: str, observation: Observation, bounds: ScopeBounds | None) -> set[str]:
    """Resolve a ranked key to the unit keys it covers within the question's scope."""
    if not key.startswith("wiki/"):
        return {key}
    if bounds is None:
        return set()
    sources = map(source_key, observation.selected_sources.get(key, ()))
    return {source for source in sources if not bounds.rejects(source)}


def _ranked_coverage(
    observation: Observation, k: int, bounds: ScopeBounds | None
) -> list[set[str]]:
    """Provide exactly one coverage set per ranked entry."""
    assert bounds is not None or not observation.selected_sources, "wiki sources require bounds"
    return [_cover(key, observation, bounds) for key in _top_keys(observation, k)]


def _recall(required: set[str], coverage: Iterable[set[str]]) -> float:
    covered = set().union(*coverage)
    recall = len(required.intersection(covered)) / len(required)
    assert 0 <= recall <= 1
    return recall


def _mrr(required: set[str], coverage: Iterable[set[str]]) -> float:
    return next(
        (1 / rank for rank, keys in enumerate(coverage, start=1) if not required.isdisjoint(keys)),
        0.0,
    )


def recall_at_k(
    observation: Observation,
    reference: SelectReference,
    k: int,
    *,
    bounds: ScopeBounds | None = None,
) -> float | None:
    """Return the required fraction covered by the first k ranked entries.

    Return None for faults or questions without requirements. Reject nonpositive k.
    Supply bounds when the observation records wiki sources.
    """
    coverage = _ranked_coverage(observation, k, bounds)
    required = set(reference.must_select)
    if observation.status == "fault" or not required:
        return None
    return _recall(required, coverage)


def mrr_at_k(
    observation: Observation,
    reference: SelectReference,
    k: int,
    *,
    bounds: ScopeBounds | None = None,
) -> float | None:
    """Return the reciprocal rank of the first entry covering a required key, or zero.

    Return None for faults or questions without requirements. Reject nonpositive k.
    Supply bounds when the observation records wiki sources.
    """
    coverage = _ranked_coverage(observation, k, bounds)
    required = set(reference.must_select)
    if observation.status == "fault" or not required:
        return None
    return _mrr(required, coverage)


def hub_set(
    observations: Mapping[str, Observation],
    references: Mapping[str, SelectReference],
    k: int,
    threshold_ratio: float,
    *,
    bounds: Mapping[str, ScopeBounds] | None = None,
) -> HubSet:
    """Count each key once per question where it appears in top k and is irrelevant.

    The threshold rounds up: ceil(non-fault questions * threshold_ratio). Empty
    selections count toward the threshold. Coverage of any required or acceptable
    key makes an entry relevant. No non-fault questions yields an empty set.
    Supply one reference per observation and bounds for each observation with wiki
    sources. Reject invalid k or ratio.
    """
    if k < 1 or not 0 < threshold_ratio <= 1:
        raise ValueError("k must be positive and threshold_ratio must be in (0, 1]")
    assert observations.keys() == references.keys(), "supply one reference for each observation"

    counts: Counter[str] = Counter()
    valid_count = 0
    for task_id, observation in observations.items():
        task_bounds = bounds.get(task_id) if bounds is not None else None
        assert task_bounds is not None or not observation.selected_sources, (
            "wiki sources require bounds"
        )
        if observation.status == "fault":
            continue
        valid_count += 1
        reference = references[task_id]
        relevant = set(reference.must_select).union(reference.acceptable)
        counts.update(
            key
            for key in set(_top_keys(observation, k))
            if relevant.isdisjoint(_cover(key, observation, task_bounds))
        )

    threshold = ceil(valid_count * threshold_ratio)
    assert valid_count == 0 or 1 <= threshold <= valid_count
    return HubSet(keys=frozenset(key for key, count in counts.items() if count >= threshold))


def _hub_share(observation: Observation, hubs: HubSet, k: int) -> float | None:
    """Compute the selected fraction of Hub keys; faults and empty selections have no share."""
    selected = _top_keys(observation, k)
    return sum(key in hubs.keys for key in selected) / len(selected) if selected else None


def _mean(values: Iterable[float | None]) -> float | None:
    """Average defined values, returning None when the denominator is empty."""
    included = [value for value in values if value is not None]
    return sum(included) / len(included) if included else None


def hub_rate_at_k(observations: Iterable[Observation], hubs: HubSet, k: int) -> float | None:
    """Average Hub shares across non-fault questions with nonempty top k.

    Count membership in the repetition's Hub set even for a question where the
    Hub key was relevant. Return None for an empty denominator; reject nonpositive k.
    """
    if k < 1:
        raise ValueError("k must be positive")
    return _mean(_hub_share(observation, hubs, k) for observation in observations)


def _means(rows: Sequence[TaskMetrics]) -> MetricMeans:
    """Aggregate already-scored questions using each metric's own denominator."""
    return MetricMeans(
        recall_at_3=_mean(row.recall_at_3 for row in rows),
        mrr_at_3=_mean(row.mrr_at_3 for row in rows),
        strict_recall_at_3=_mean(row.strict_recall_at_3 for row in rows),
        strict_mrr_at_3=_mean(row.strict_mrr_at_3 for row in rows),
        hub_rate_at_3=_mean(row.hub_share for row in rows),
        fault_rate=sum(row.status == "fault" for row in rows) / len(rows) if rows else None,
    )


def _task_metrics(case: MetricCase, hubs: HubSet, k: int) -> TaskMetrics:
    observation = case.observation
    required = set(case.reference.must_select)
    strict_recall = strict_mrr = None
    if observation.status != "fault" and required:
        direct = [set() if key.startswith("wiki/") else {key} for key in _top_keys(observation, k)]
        strict_recall = _recall(required, direct)
        strict_mrr = _mrr(required, direct)
    bounds = case.task.scope_bounds
    return TaskMetrics(
        task_id=case.task.task_id,
        level=case.task.level,
        recall_at_3=recall_at_k(observation, case.reference, k, bounds=bounds),
        mrr_at_3=mrr_at_k(observation, case.reference, k, bounds=bounds),
        strict_recall_at_3=strict_recall,
        strict_mrr_at_3=strict_mrr,
        hub_share=_hub_share(observation, hubs, k),
        status=observation.status,
    )


def summarize_metrics(
    cases: Sequence[MetricCase], *, k: int = 3, threshold_ratio: float = 1 / 3
) -> MetricsSummary:
    """Score exactly one repetition. Each task must appear at most once.

    Recompute the Hub set for each call and reuse it for every level. The
    conventional @3 field names report the supplied k, recorded in the summary.
    Reject invalid k or threshold_ratio even when there are no questions.
    """
    observations = {case.task.task_id: case.observation for case in cases}
    assert len(observations) == len(cases), "task IDs must be unique within a repetition"
    references = {case.task.task_id: case.reference for case in cases}
    bounds = {case.task.task_id: case.task.scope_bounds for case in cases}
    hubs = hub_set(observations, references, k, threshold_ratio, bounds=bounds)

    rows: list[TaskMetrics] = []
    by_level: defaultdict[SelectionLevel, list[TaskMetrics]] = defaultdict(list)
    for case in cases:
        row = _task_metrics(case, hubs, k)
        rows.append(row)
        by_level[row.level].append(row)

    assert len(rows) == len(cases)
    return MetricsSummary(
        k=k,
        hubs=hubs,
        tasks=rows,
        by_level={level: _means(group) for level, group in by_level.items()},
        overall=_means(rows),
    )


def summarize_repeats(
    records: Iterable[RunRecord], cases: Sequence[DatasetCase]
) -> dict[int, MetricsSummary]:
    """Compute one independent summary per recorded repetition."""
    by_id = {case.task.task_id: case for case in cases}
    groups: defaultdict[int, list[MetricCase]] = defaultdict(list)
    for record in records:
        case = by_id[record.task_id]
        observation = Observation(
            selected_keys=record.selected_keys,
            selected_sources=record.selected_sources,
            filtered_keys=record.filtered_keys,
            status=record.status,
            fault_code=record.fault_code,
        )
        groups[record.repeat_index].append(
            MetricCase(task=case.task, reference=case.reference, observation=observation)
        )
    return {index: summarize_metrics(group) for index, group in groups.items()}
