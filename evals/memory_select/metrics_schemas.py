"""Inputs and results for one repetition of the retrieval metrics."""

from pydantic import BaseModel, ConfigDict, Field

from .schemas import Observation, SelectionLevel, SelectionStatus, SelectReference, SelectTask

METRIC_FIELDS = (
    "recall_at_3",
    "mrr_at_3",
    "hub_rate_at_3",
    "strict_recall_at_3",
    "strict_mrr_at_3",
)


class _MetricModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MetricCase(_MetricModel):
    """One question, its reference, and its actual post-filter selection."""

    task: SelectTask
    reference: SelectReference
    observation: Observation


class TaskMetrics(_MetricModel):
    """A null metric means that this question is outside its denominator."""

    task_id: str
    level: SelectionLevel
    recall_at_3: float | None
    mrr_at_3: float | None
    strict_recall_at_3: float | None
    strict_mrr_at_3: float | None
    hub_share: float | None
    status: SelectionStatus


class HubSet(_MetricModel):
    """The keys that meet the threshold within the same repetition."""

    keys: frozenset[str]


class MetricMeans(_MetricModel):
    """Question-weighted means for one group, with faults counted separately."""

    recall_at_3: float | None
    mrr_at_3: float | None
    strict_recall_at_3: float | None
    strict_mrr_at_3: float | None
    hub_rate_at_3: float | None
    fault_rate: float | None


class MetricsSummary(_MetricModel):
    """Per-question, per-level, and overall metrics for one repetition."""

    k: int = Field(gt=0)
    hubs: HubSet
    tasks: list[TaskMetrics]
    by_level: dict[SelectionLevel, MetricMeans]
    overall: MetricMeans
