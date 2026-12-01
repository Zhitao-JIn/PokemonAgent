"""knowledge_pairing 配对差值、分层汇总、盘点门与报告渲染测试。"""

from __future__ import annotations

import json
from pathlib import Path

from evals.common.knowledge_pairing import (
    ArmOutcome,
    PairedCaseRef,
    PairedOutcome,
    compute_pair_deltas,
    evaluate_paired_outcome,
    render_markdown_report,
    scan_brain_calls_inventory,
    summarize_pairing,
)


def _ref(case_id: str, query_id: str, *, tags: list[str] | None = None) -> PairedCaseRef:
    """构造带 synthetic 标记的配对用例索引。"""
    return PairedCaseRef(
        case_id=case_id,
        capability="choose",
        query_id=query_id,
        split="synthetic",
        scene="walk",
        tags=tags or [],
        synthetic=True,
    )


def test_parsed_without_common_scores_is_unscorable_and_excluded() -> None:
    """两臂均已解析但无共同有限评分（如 grader 缺席）时记为 unscorable 且不进分母。"""
    ref = _ref("c-unscorable", "q-u")
    out_a = ArmOutcome(
        arm="A_none",
        parsed=True,
        legal=True,
        scores={"quality": None},
        failure_kind="grader_absent_or_uncertain",
        calls=1,
    )
    out_b = ArmOutcome(
        arm="B_atoms",
        parsed=True,
        legal=True,
        scores={"quality": None},
        failure_kind="grader_absent_or_uncertain",
        calls=1,
    )
    paired = evaluate_paired_outcome(ref, out_a, out_b, context_status="ok")
    assert paired.status == "unscorable"
    assert compute_pair_deltas([paired], ["quality"]) == []
    report = summarize_pairing([paired], capability="choose", primary_metrics=["quality"])
    assert report.overall.unscorable_cases == 1
    assert report.overall.paired_cases == 0
    assert report.failure_counts.grader_absent_or_uncertain == 2


def test_paired_deltas_and_summary_exclude_unpaired_and_unscorable() -> None:
    """unpaired_missing、unpaired_fault 与 unscorable 均不进入配对分母。"""
    outcomes: list[PairedOutcome] = [
        evaluate_paired_outcome(
            _ref("gain", "q-gain", tags=["read_screen"]),
            ArmOutcome(arm="A_none", parsed=True, legal=True, scores={"acceptable": 0.0}, calls=1),
            ArmOutcome(arm="B_atoms", parsed=True, legal=True, scores={"acceptable": 1.0}, calls=1),
            context_status="ok",
            non_knowledge_hash_a="h0",
            non_knowledge_hash_b="h0",
        ),
        evaluate_paired_outcome(
            _ref("empty_b", "q-empty"),
            ArmOutcome(arm="A_none", parsed=True, legal=True, scores={"acceptable": 1.0}, calls=1),
            ArmOutcome(arm="B_atoms", parsed=True, legal=True, scores={"acceptable": 1.0}, calls=1),
            context_status="empty",
            non_knowledge_hash_a="h1",
            non_knowledge_hash_b="h1",
        ),
        evaluate_paired_outcome(
            _ref("fault_b", "q-fault"),
            ArmOutcome(arm="A_none", parsed=True, legal=True, scores={"acceptable": 1.0}, calls=1),
            ArmOutcome(
                arm="B_atoms",
                parsed=False,
                legal=None,
                scores={},
                failure="pc0a fault",
                failure_kind="pc0a_fault",
                calls=0,
            ),
            context_status="fault",
            non_knowledge_hash_a="h2",
            non_knowledge_hash_b="h2",
        ),
        evaluate_paired_outcome(
            _ref("missing_b", "q-missing"),
            ArmOutcome(arm="A_none", parsed=True, legal=True, scores={"acceptable": 1.0}, calls=1),
            ArmOutcome(arm="B_atoms", parsed=False, legal=None, scores={}, calls=0),
            context_status="missing",
            non_knowledge_hash_a="h3",
            non_knowledge_hash_b="h3",
        ),
        evaluate_paired_outcome(
            _ref("parse_fail", "q-parse"),
            ArmOutcome(arm="A_none", parsed=True, legal=True, scores={"acceptable": 1.0}, calls=1),
            ArmOutcome(
                arm="B_atoms",
                parsed=False,
                legal=None,
                scores={},
                failure="bad json",
                failure_kind="parse_failure",
                calls=1,
            ),
            context_status="ok",
            non_knowledge_hash_a="h4",
            non_knowledge_hash_b="h4",
        ),
    ]

    deltas = compute_pair_deltas(outcomes, ["acceptable"])
    assert [(item.case_id, item.verdict, item.delta) for item in deltas] == [
        ("gain", "up", 1.0),
        ("empty_b", "same", 0.0),
    ]
    report = summarize_pairing(
        outcomes,
        capability="choose",
        primary_metrics=["acceptable"],
        uncovered_reasons=["冻结 case 缺失"],
    )
    assert report.overall.total_cases == 5
    assert report.overall.paired_cases == 2
    assert report.overall.empty_b_cases == 1
    assert report.overall.unpaired_fault_cases == 1
    assert report.overall.unpaired_missing_cases == 1
    assert report.overall.unscorable_cases == 1
    assert report.overall.metrics[0].paired_n == 2
    assert report.overall.metrics[0].up == 1
    assert report.overall.metrics[0].same == 1
    assert report.external_call_count == 0
    assert report.fake_call_count == 8
    assert (
        report.failure_counts.pairing_missing,
        report.failure_counts.pc0a_empty,
        report.failure_counts.pc0a_fault,
        report.failure_counts.llm_parse_or_request_failure,
    ) == (1, 1, 1, 1)
    assert any(item.stratum == "choose|context_status=empty" for item in report.strata)

    markdown = render_markdown_report(report)
    assert "PC0b-knowledge" in markdown
    assert "未覆盖及原因" in markdown


def test_inventory_gate_reports_missing_and_counts_loadable_in_tmp_dir(tmp_path: Path) -> None:
    """盘点门在缺文件时标缺失，在临时完整目录中如实统计可加载 case 数。"""
    real_rows = scan_brain_calls_inventory()
    assert real_rows
    assert all(row.status == "缺失" and row.loadable_cases == 0 for row in real_rows)

    cap_dir = tmp_path / "v_fake" / "choose"
    cap_dir.mkdir(parents=True)
    (cap_dir / "manifest.json").write_text(json.dumps({"version": "v_fake"}), encoding="utf-8")
    (cap_dir / "inputs.jsonl").write_text('{"case_id":"a"}\n{"case_id":"b"}\n', encoding="utf-8")
    (cap_dir / "references.jsonl").write_text(
        '{"case_id":"a"}\n{"case_id":"b"}\n', encoding="utf-8"
    )

    tmp_rows = scan_brain_calls_inventory(tmp_path)
    choose_row = next(row for row in tmp_rows if row.capability == "choose")
    plan_row = next(row for row in tmp_rows if row.capability == "plan")
    assert choose_row.status == "可加载"
    assert choose_row.loadable_cases == 2
    assert plan_row.status == "缺失"
