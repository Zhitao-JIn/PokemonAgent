"""以注入的内存检索回调演示知识检索评测。"""

from pathlib import Path

import pytest
from pydantic import ValidationError

from evals.memory_store_recall.knowledge_recall import (
    BlacklistEntry,
    DuplicateQueryId,
    KnowledgeQuery,
    KnowledgeRecallSolver,
    RecallHit,
    Relevance,
    SampleRef,
    UnknownAtomUUID,
    read_blacklist,
)


def _example_queries() -> list[KnowledgeQuery]:
    """构造变长、无答案与语义改写的三条查询。"""
    return [
        KnowledgeQuery(
            query_id="find-exit",
            sample_ref=SampleRef(dataset="example", sample_id="exit", layer="run"),
            scene="walk",
            overlay="none",
            map_id=12,
            goal="走到出口",
            query_text="query for the exit",
            category="变长",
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
            sample_ref=SampleRef(dataset="example", sample_id="cure", layer="keyframe"),
            scene="walk",
            overlay="none",
            map_id=1,
            goal="用药解毒",
            query_text="query for medicine",
            category="无答案",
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
            category="改写",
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
            RecallHit(atom_uuid="move", content="可以移动", score=0.8),
            RecallHit(atom_uuid="door", content="门", score=0.5),
        ],
        "query for medicine": [RecallHit(atom_uuid="move", content="移动", score=None)],
        "query for route": [],
    }

    def recall(query_text: str, limit: int) -> list[RecallHit]:
        """根据查询文本返回事先准备好的有序命中。"""
        assert limit == 5
        return rankings[query_text]

    topics = {"door": "travel", "route": "travel", "move": "movement"}

    ticks = iter([0.0, 0.010, 0.100, 0.120, 0.200, 0.230])
    report = KnowledgeRecallSolver(recall, clock=lambda: next(ticks)).evaluate(queries, topics)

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
    assert report.queries[0].hits[1].score == 0.5
    assert report.overall.mean_returned_count == 1
    assert report.overall.no_answer_empty_rate == 0
    assert report.overall.no_answer_false_returns == 1
    assert report.overall.latency_p50_ms == pytest.approx(20)
    assert report.overall.latency_p95_ms == pytest.approx(29)
    assert report.by_layer["keyframe"].latency_p95_ms == pytest.approx(20)
    assert report.by_category["无答案"].query_count == 1
    assert report.by_category["专名"].query_count == 0


def test_blacklist_excludes_scoped_gold_and_hits_before_scoring(tmp_path: Path) -> None:
    """通过公开加载器读取样本排除和全局排除。"""
    path = tmp_path / "blacklist.json"
    assert read_blacklist(path) == []
    path.write_text(
        '[{"atom_uuid":"route","reason":"sample overlap","sample_ids":["example/route"]},'
        '{"atom_uuid":"move","reason":"all samples","sample_ids":"*"}]',
        encoding="utf-8",
    )
    queries = _example_queries()
    hits = [RecallHit(atom_uuid=atom, content=atom, score=0.5) for atom in ("route", "move")]
    topics = {"door": "travel", "route": "travel", "move": "movement"}

    report = KnowledgeRecallSolver(lambda _text, _limit: hits).evaluate(
        queries, topics, read_blacklist(path)
    )

    assert report.blacklist.excluded_hits == 4
    assert report.blacklist.excluded_must == 1
    assert report.blacklist.affected_query_ids == [query.query_id for query in queries]
    assert report.queries[0].must == ["door", "route"]
    assert report.queries[0].helpful == []
    assert report.queries[0].recall_at_5 == 0.5
    assert report.queries[2].recall_at_5 is None
    assert report.queries[2].category == "改写"
    assert report.overall.scored_query_count == 1
    assert report.overall.no_answer_false_returns == 1


@pytest.mark.parametrize("category", ["无答案", "变长"])
def test_category_must_cardinality_is_validated(category: str) -> None:
    """无答案和变长均拒绝只有一个 must 的查询。"""
    fields = _example_queries()[2].model_dump()
    fields["category"] = category

    with pytest.raises(ValidationError, match="category_must_mismatch"):
        KnowledgeQuery.model_validate(fields)


def test_references_are_validated_before_recall() -> None:
    """非法查询批次在调用回调前报具名错误。"""
    queries = _example_queries()
    topics = {"door": "travel", "route": "travel", "move": "movement"}

    def recall(_text: str, _limit: int) -> list[RecallHit]:
        """校验失败时回调不可达。"""
        pytest.fail("unexpected recall")

    solver = KnowledgeRecallSolver(recall)
    with pytest.raises(DuplicateQueryId, match="find-exit"):
        solver.evaluate([queries[0], queries[0]], topics)
    with pytest.raises(UnknownAtomUUID, match="route"):
        solver.evaluate([queries[2]], {})
    with pytest.raises(UnknownAtomUUID, match="blacklist"):
        solver.evaluate(
            queries, topics, [BlacklistEntry(atom_uuid="unknown", reason="test", sample_ids="*")]
        )
