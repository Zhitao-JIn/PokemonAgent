"""以注入的内存检索回调演示知识检索评测。"""

import pytest

from evals.memory_store_recall.knowledge_recall import (
    KnowledgeQuery,
    KnowledgeRecallSolver,
    RecallHit,
    Relevance,
    SampleRef,
)


def _example_queries() -> list[KnowledgeQuery]:
    return [
        KnowledgeQuery(
            query_id="find-exit",
            sample_ref=SampleRef(dataset="example", sample_id="exit", layer="run"),
            scene="walk",
            overlay="none",
            map_id=12,
            goal="走到出口",
            query_text="query for the exit",
            relevant=[
                Relevance(atom_uuid="door", grade="must"),
                Relevance(atom_uuid="route", grade="must"),
                Relevance(atom_uuid="move", grade="helpful"),
            ],
            gaps=["如何辨认目的地的具体门口"],
            excluded_topics=[],
            note="带缺口的查询仍有库内金标。",
        ),
        KnowledgeQuery(
            query_id="use-medicine",
            sample_ref=SampleRef(dataset="example", sample_id="cure", layer="task"),
            scene="walk",
            overlay="none",
            map_id=1,
            goal="用药解毒",
            query_text="query for medicine",
            relevant=[],
            gaps=["解毒药的使用方式"],
            excluded_topics=[],
            note="纯缺口不进入 Recall 或 MRR 分母。",
        ),
        KnowledgeQuery(
            query_id="read-route",
            sample_ref=SampleRef(dataset="example", sample_id="route", layer="task"),
            scene="walk",
            overlay="none",
            map_id=1,
            goal="找到南向路线",
            query_text="query for route",
            relevant=[Relevance(atom_uuid="route", grade="must")],
            gaps=[],
            excluded_topics=[],
            note="存在库内金标但未命中，计零分。",
        ),
    ]


def test_recall_scores_must_atoms_and_reports_library_gaps_separately() -> None:
    queries = _example_queries()
    rankings = {
        "query for the exit": [
            RecallHit(atom_uuid="move", content="可以移动"),
            RecallHit(atom_uuid="door", content="门"),
        ],
        "query for medicine": [RecallHit(atom_uuid="move", content="移动")],
        "query for route": [],
    }

    def recall(query_text: str, limit: int) -> list[RecallHit]:
        assert limit == 5
        return rankings[query_text]

    topics = {"door": "travel", "route": "travel", "move": "movement"}

    report = KnowledgeRecallSolver(recall).evaluate(queries, topics)

    assert report.overall.scored_query_count == 2
    assert report.overall.recall_at_5 == 0.25
    assert report.overall.mrr == 0.25
    assert report.overall.mean_knowledge_chars == pytest.approx(7 / 3)
    assert report.overall.max_knowledge_chars == 5
    assert report.overall.hubs[0].atom_uuid == "move"
    assert report.overall.hubs[0].rate == pytest.approx(2 / 3)
    assert report.by_layer["run"].recall_at_5 == 0.5
    assert report.by_layer["task"].recall_at_5 == 0
    assert report.by_topic["travel"].recall_at_5 == 0.25
    assert report.by_topic["movement"].recall_at_5 is None
    assert report.overall.gap_query_count == report.overall.gap_count == 2
    assert [gap.query_id for gap in report.gaps] == ["find-exit", "use-medicine"]
    assert report.queries[1].recall_at_5 is None
