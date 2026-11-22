"""知识检索报告、共享评分与离线阈值扫描。"""

from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Mapping, Sequence
from functools import partial
from itertools import pairwise
from pathlib import Path
from statistics import mean, quantiles
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, ValidationError, model_validator
from pydantic_core import PydanticCustomError

from .compare import retrieval_metrics

TOP_K = 5
THRESHOLDS = tuple(value / 100 for value in range(30, 71, 5))
Category = Literal["专名", "改写", "无答案", "变长"]
CATEGORIES: tuple[Category, ...] = ("专名", "改写", "无答案", "变长")
SampleId = Annotated[str, StringConstraints(pattern=r"^[^/\s]+/[^/\s]+$")]


class SampleRef(BaseModel):
    dataset: str
    sample_id: str
    layer: Literal["run", "task", "keyframe"]


class QueryFrame(BaseModel):
    query_id: str
    sample_ref: SampleRef
    scene: str
    overlay: str
    map_id: int | None
    goal: str
    query_text: str = Field(min_length=1)
    excluded_topics: list[str]


class Relevance(BaseModel):
    atom_uuid: str
    grade: Literal["must", "helpful"]


class KnowledgeQuery(QueryFrame):
    category: Category
    category_literal: str | None = Field(default=None, pattern=r"\S")
    relevant: list[Relevance]
    gaps: list[str]
    note: str

    @model_validator(mode="after")
    def validate_category(self) -> KnowledgeQuery:
        """校验原始 must 数与类别，并检查专名证据出现在查询里。"""
        must_count = sum(entry.grade == "must" for entry in self.relevant)
        expected = {0: ("无答案",), 1: ("专名", "改写")}.get(must_count, ("变长",))
        if self.category not in expected:
            raise PydanticCustomError(
                "category_must_mismatch", f"{self.category}: {must_count} must labels"
            )
        literal = self.category_literal
        if self.category == "专名" and (not literal or literal not in self.query_text):
            raise PydanticCustomError("category_literal_missing", "missing named literal in query")
        if self.category != "专名" and literal is not None:
            raise PydanticCustomError("category_literal_unexpected", "unexpected literal")
        return self


class BlacklistEntry(BaseModel):
    atom_uuid: str = Field(min_length=1)
    reason: str = Field(min_length=1)
    sample_ids: Annotated[list[SampleId], Field(min_length=1)] | Literal["*"]


class RecallHit(BaseModel):
    atom_uuid: str
    content: str
    score: float | None = Field(ge=0, le=1)


class QueryResult(BaseModel):
    query_id: str
    category: Category
    hits: list[RecallHit]
    must: list[str]
    helpful: list[str]
    recall_at_5: float | None
    mrr: float | None
    knowledge_chars: int
    latency_ms: float = Field(ge=0, allow_inf_nan=False)
    observed_scores: list[float | None]


class Gap(BaseModel):
    query_id: str
    descriptions: list[str]


class Hub(BaseModel):
    atom_uuid: str
    topic: str
    query_count: int
    rate: float


class Metrics(BaseModel):
    query_count: int
    scored_query_count: int
    recall_at_5: float | None
    mrr: float | None
    mean_returned_count: float | None
    no_answer_empty_rate: float | None
    no_answer_false_returns: int


class RecallMetrics(Metrics):
    mean_knowledge_chars: float | None
    max_knowledge_chars: int
    hubs: list[Hub]
    gap_query_count: int
    gap_count: int
    latency_p50_ms: float | None
    latency_p95_ms: float | None


class BlacklistStats(BaseModel):
    excluded_hits: int
    affected_query_ids: list[str]
    excluded_must: int


class RecallReport(BaseModel):
    overall: RecallMetrics
    by_layer: dict[str, RecallMetrics]
    by_topic: dict[str, RecallMetrics]
    by_category: dict[Category, RecallMetrics]
    blacklist: BlacklistStats
    gaps: list[Gap]
    queries: list[QueryResult]


class SweepPoint(Metrics):
    threshold: float


class SweepReport(BaseModel):
    points: list[SweepPoint]
    non_monotonic_query_ids: list[str]
    unscored_hit_count: int


class SweepInputError(ValueError):
    """输入报告缺失、不可读或不符合报告契约。"""


def score_query(
    query_id: str,
    category: Category,
    hits: list[RecallHit],
    must: list[str],
    helpful: list[str],
    latency_ms: float,
) -> QueryResult:
    """按当前的有序命中和有效金标重新计分。"""
    ranked = [hit.atom_uuid for hit in hits]
    recall, rank = retrieval_metrics(ranked, must, TOP_K) if must else (None, None)
    return QueryResult(
        query_id=query_id,
        category=category,
        hits=hits,
        must=must,
        helpful=helpful,
        recall_at_5=recall,
        mrr=rank,
        knowledge_chars=sum(len(hit.content) for hit in hits),
        latency_ms=latency_ms,
        observed_scores=[hit.score for hit in hits],
    )


def summarize_metrics(rows: Sequence[QueryResult]) -> Metrics:
    """在可评分查询上计算 Recall/MRR，在原始无答案类上计算空返回与误返回。"""
    recalls = [row.recall_at_5 for row in rows if row.recall_at_5 is not None]
    ranks = [row.mrr for row in rows if row.mrr is not None]
    no_answer = [row for row in rows if row.category == "无答案"]
    return Metrics(
        query_count=len(rows),
        scored_query_count=len(recalls),
        recall_at_5=mean(recalls) if recalls else None,
        mrr=mean(ranks) if ranks else None,
        mean_returned_count=mean(len(row.hits) for row in rows) if rows else None,
        no_answer_empty_rate=mean(not row.hits for row in no_answer) if no_answer else None,
        no_answer_false_returns=sum(len(row.hits) for row in no_answer),
    )


def _latency_percentiles(values: list[float]) -> tuple[float | None, float | None]:
    """取等距分位点中的 P50 和 P95。"""
    if len(values) < 2:
        value = values[0] if values else None
        return value, value
    cutoffs = quantiles(values, n=20, method="inclusive")
    return cutoffs[9], cutoffs[18]


def summarize_recall(
    rows: Sequence[QueryResult], topics: Mapping[str, str], gaps: Mapping[str, Sequence[str]]
) -> RecallMetrics:
    """汇总检索指标、正文长度、hub、缺口与延迟。"""
    counts = Counter(hit.atom_uuid for row in rows for hit in row.hits)
    hubs = [
        Hub(atom_uuid=atom, topic=topics[atom], query_count=count, rate=count / len(rows))
        for atom, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:TOP_K]
    ]
    lengths = [row.knowledge_chars for row in rows]
    p50, p95 = _latency_percentiles([row.latency_ms for row in rows])
    return RecallMetrics(
        **summarize_metrics(rows).model_dump(),
        mean_knowledge_chars=mean(lengths) if lengths else None,
        max_knowledge_chars=max(lengths, default=0),
        hubs=hubs,
        gap_query_count=sum(row.query_id in gaps for row in rows),
        gap_count=sum(len(gaps.get(row.query_id, ())) for row in rows),
        latency_p50_ms=p50,
        latency_p95_ms=p95,
    )


def build_report(
    rows: Sequence[QueryResult],
    layers: Mapping[str, list[QueryResult]],
    topics: Mapping[str, list[QueryResult]],
    atom_topics: Mapping[str, str],
    gaps: Mapping[str, Sequence[str]],
    blacklist: BlacklistStats,
) -> RecallReport:
    """组装冻结报告，空类别也保留汇总。"""
    summarize = partial(summarize_recall, topics=atom_topics, gaps=gaps)
    return RecallReport(
        overall=summarize(rows),
        by_layer={name: summarize(group) for name, group in sorted(layers.items())},
        by_topic={name: summarize(group) for name, group in sorted(topics.items())},
        by_category={
            category: summarize([row for row in rows if row.category == category])
            for category in CATEGORIES
        },
        blacklist=blacklist,
        gaps=[Gap(query_id=query_id, descriptions=items) for query_id, items in gaps.items()],
        queries=rows,
    )


def _point(rows: Sequence[QueryResult], threshold: float) -> SweepPoint:
    """滤掉未知或不足门槛的分数，保持存活项的相对顺序。"""
    filtered: list[QueryResult] = []
    for row in rows:
        hits = [hit for hit in row.hits if hit.score is not None and hit.score >= threshold]
        filtered.append(
            score_query(row.query_id, row.category, hits, row.must, row.helpful, row.latency_ms)
        )
    return SweepPoint(threshold=threshold, **summarize_metrics(filtered).model_dump())


def _non_monotonic(observed: Sequence[float | None]) -> bool:
    """检测已知分数间是否存在上升。"""
    scores = [score for score in observed if score is not None]
    return any(left < right for left, right in pairwise(scores))


def sweep(report: RecallReport) -> SweepReport:
    """扫描可见候选，并用过滤前的排名检测分数单调性。"""
    return SweepReport(
        points=[_point(report.queries, threshold) for threshold in THRESHOLDS],
        non_monotonic_query_ids=[
            row.query_id for row in report.queries if _non_monotonic(row.observed_scores)
        ],
        unscored_hit_count=sum(hit.score is None for row in report.queries for hit in row.hits),
    )


def main() -> None:
    """校验输入报告并写出离线扫描结果。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = RecallReport.model_validate_json(args.report.read_bytes())
    except (OSError, ValidationError) as error:
        raise SweepInputError(f"cannot read recall report {args.report}: {error}") from error
    args.output.write_text(sweep(report).model_dump_json(indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
