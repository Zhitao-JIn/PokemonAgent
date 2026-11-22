"""用假召回报告演示离线阈值扫描。"""

from pathlib import Path

import pytest

from evals.memory_store_recall.knowledge_recall import (
    BlacklistEntry,
    KnowledgeQuery,
    KnowledgeRecallSolver,
    RecallHit,
    Relevance,
    SampleRef,
)
from evals.memory_store_recall.knowledge_sweep import SweepInputError, main, sweep


def test_sweep_recomputes_rank_and_reports_increasing_raw_scores() -> None:
    """同一低阈值报告可诊断被黑名单隐藏的分数倒挂。"""
    answer = KnowledgeQuery(
        query_id="named",
        sample_ref=SampleRef(dataset="example", sample_id="menu", layer="keyframe"),
        scene="battle_menu",
        overlay="choice",
        map_id=12,
        goal="打开 FIGHT",
        query_text="打开 FIGHT",
        category="专名",
        category_literal="FIGHT",
        relevant=[Relevance(atom_uuid="battle", grade="must")],
        excluded_topics=[],
        gaps=[],
        note="测试菜单字面。",
    )
    absent = KnowledgeQuery(
        query_id="absent",
        sample_ref=SampleRef(dataset="example", sample_id="weather", layer="run"),
        scene="walk",
        overlay="none",
        map_id=12,
        goal="查明天气预报",
        query_text="查明天气预报",
        category="无答案",
        relevant=[],
        excluded_topics=[],
        gaps=["天气预报"],
        note="测试无答案。",
    )
    hits = {
        answer.query_text: [
            RecallHit(atom_uuid="overlap", content="排除", score=0.30),
            RecallHit(atom_uuid="noise", content="干扰", score=0.50),
            RecallHit(atom_uuid="battle", content="FIGHT", score=0.50),
        ],
        absent.query_text: [
            RecallHit(atom_uuid="noise", content="干扰", score=0.40),
            RecallHit(atom_uuid="battle", content="无分数", score=None),
        ],
    }
    topics = {"overlap": "guide", "noise": "guide", "battle": "battle"}
    blacklist = [BlacklistEntry(atom_uuid="overlap", reason="overlap", sample_ids=["example/menu"])]
    report = KnowledgeRecallSolver(lambda text, _limit: hits[text]).evaluate(
        [answer, absent], topics, blacklist
    )

    result = sweep(type(report).model_validate_json(report.model_dump_json()))

    assert [point.threshold for point in result.points] == [
        0.30,
        0.35,
        0.40,
        0.45,
        0.50,
        0.55,
        0.60,
        0.65,
        0.70,
    ]
    assert result.non_monotonic_query_ids == ["named"]
    assert result.unscored_hit_count == 1
    assert result.points[2].no_answer_false_returns == 1
    assert result.points[3].no_answer_false_returns == 0
    assert result.points[3].no_answer_empty_rate == 1
    assert result.points[4].recall_at_5 == 1
    assert result.points[4].mrr == 0.5
    assert result.points[4].mean_returned_count == 1
    assert result.points[5].recall_at_5 == result.points[5].mrr == 0


def test_sweep_cli_reports_invalid_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """无法读取报告时，CLI 给出具名错误且不产生输出。"""
    report = tmp_path / "invalid.json"
    report.write_text("{", encoding="utf-8")
    output = tmp_path / "sweep.json"
    monkeypatch.setattr(
        "sys.argv", ["knowledge_sweep", "--report", str(report), "--output", str(output)]
    )

    with pytest.raises(SweepInputError, match="invalid.json"):
        main()

    assert not output.exists()
