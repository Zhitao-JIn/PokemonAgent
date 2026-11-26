"""Compute retrieval metrics from the ordered selections of one repetition."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from math import ceil

from .metrics_schemas import HubSet, MetricCase, MetricMeans, MetricsSummary, TaskMetrics
from .schemas import Observation, SelectionLevel, SelectReference


def _top_keys(observation: Observation, k: int) -> list[str]:
    """Keep the first k client-selected keys in rank order; fault selections are unusable."""
    if k < 1:
        raise ValueError("k must be positive")
    return [] if observation.status == "fault" else observation.selected_keys[:k]


def recall_at_k(observation: Observation, reference: SelectReference, k: int) -> float | None:
    """Return the fraction of required keys present in the first k ranked keys.

    Return None for faults or questions with no required keys. Reject nonpositive k.
    """
    selected = _top_keys(observation, k)
    required = set(reference.must_select)
    if observation.status == "fault" or not required:
        return None
    recall = len(required.intersection(selected)) / len(required)
    assert 0 <= recall <= 1
    return recall


def mrr_at_k(observation: Observation, reference: SelectReference, k: int) -> float | None:
    """Return the reciprocal rank of the first required hit, or zero if it is absent.

    Return None for faults or questions with no required keys. Reject nonpositive k.
    """
    selected = _top_keys(observation, k)
    required = set(reference.must_select)
    if observation.status == "fault" or not required:
        return None
    return next((1 / rank for rank, key in enumerate(selected, start=1) if key in required), 0.0)


def hub_set(
    observations: Mapping[str, Observation],
    references: Mapping[str, SelectReference],
    k: int,
    threshold_ratio: float,
) -> HubSet:
    """Count each key once per question where it appears in top k and is irrelevant.

    The threshold rounds up: ceil(non-fault questions * threshold_ratio). Empty
    selections count toward the threshold. Keys in must_select or acceptable
    are relevant for that question. No non-fault questions yields an empty set.
    Both mappings must cover the same question IDs. Reject invalid k or ratio.
    """
    if k < 1 or not 0 < threshold_ratio <= 1:
        raise ValueError("k must be positive and threshold_ratio must be in (0, 1]")
    assert observations.keys() == references.keys(), "supply one reference for each observation"

    counts: Counter[str] = Counter()
    valid_count = 0
    for task_id, observation in observations.items():
        if observation.status == "fault":
            continue
        valid_count += 1
        reference = references[task_id]
        counts.update(
            set(_top_keys(observation, k)).difference(reference.must_select, reference.acceptable)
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
        hub_rate_at_3=_mean(row.hub_share for row in rows),
        fault_rate=sum(row.status == "fault" for row in rows) / len(rows) if rows else None,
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
    hubs = hub_set(observations, references, k, threshold_ratio)

    rows: list[TaskMetrics] = []
    by_level: defaultdict[SelectionLevel, list[TaskMetrics]] = defaultdict(list)
    for case in cases:
        row = TaskMetrics(
            task_id=case.task.task_id,
            level=case.task.level,
            recall_at_3=recall_at_k(case.observation, case.reference, k),
            mrr_at_3=mrr_at_k(case.observation, case.reference, k),
            hub_share=_hub_share(case.observation, hubs, k),
            status=case.observation.status,
        )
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
