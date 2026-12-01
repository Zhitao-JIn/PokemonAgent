"""配对 join、单用例结局分类、B-A 差值与分层汇总。"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence

from pydantic import BaseModel

from .models import (
    ArmOutcome,
    ArmParityError,
    Capability,
    FailureCounts,
    FingerprintMismatchError,
    InventoryRow,
    KnowledgeContext,
    MetricSummary,
    PairDelta,
    PairedCaseRef,
    PairedOutcome,
    PairingReport,
    StratifiedSummary,
)
from .render import non_knowledge_hash

_FAILURE_KEYS = (
    "pairing_missing",
    "pc0a_empty",
    "pc0a_fault",
    "render_or_hash_mismatch",
    "llm_parse_or_request_failure",
    "illegal_action",
    "grader_absent_or_uncertain",
    "version_or_fingerprint_mismatch",
)


def verify_arm_parity(request_a: BaseModel, request_b: BaseModel) -> tuple[str, str]:
    """核验 A/B 两臂除 knowledge 外完全一致；不一致立即抛出 ArmParityError。"""
    hash_a = non_knowledge_hash(request_a)
    hash_b = non_knowledge_hash(request_b)
    if hash_a != hash_b:
        raise ArmParityError(f"两臂 non_knowledge_hash 不一致: {hash_a} != {hash_b}")
    return hash_a, hash_b


def join_case_contexts(
    refs: Sequence[PairedCaseRef],
    contexts_by_query_id: Mapping[str, KnowledgeContext],
    *,
    expected_fingerprints: Mapping[str, str] | None = None,
) -> dict[str, KnowledgeContext | None]:
    """按 case_id -> query_id 关联知识上下文；指纹不匹配直接抛异常停止。"""
    joined: dict[str, KnowledgeContext | None] = {}
    for ref in refs:
        context = contexts_by_query_id.get(ref.query_id)
        if (
            context is not None
            and expected_fingerprints is not None
            and ref.query_id in expected_fingerprints
            and context.retrieval_fingerprint != expected_fingerprints[ref.query_id]
        ):
            raise FingerprintMismatchError(
                f"query_id={ref.query_id} retrieval_fingerprint 不符: "
                f"{context.retrieval_fingerprint} != {expected_fingerprints[ref.query_id]}"
            )
        joined[ref.case_id] = context
    return joined


def _has_common_score(outcome_a: ArmOutcome, outcome_b: ArmOutcome) -> bool:
    """判断两臂是否至少存在一个双侧皆为有限数值的指标。"""
    common = set(outcome_a.scores).intersection(outcome_b.scores)
    return any(
        outcome_a.scores[key] is not None and outcome_b.scores[key] is not None for key in common
    )


def evaluate_paired_outcome(
    case: PairedCaseRef,
    outcome_a: ArmOutcome,
    outcome_b: ArmOutcome,
    *,
    context_status: str,
    non_knowledge_hash_a: str = "",
    non_knowledge_hash_b: str = "",
    knowledge_render_hash_a: str = "",
    knowledge_render_hash_b: str = "",
) -> PairedOutcome:
    """依据配对状态与两臂解析/可评状态定性 PairedOutcome；未配对不进差值分母。"""
    assert context_status in ("ok", "empty", "fault", "missing"), (
        f"非法 context_status: {context_status}"
    )
    if (
        non_knowledge_hash_a
        and non_knowledge_hash_b
        and non_knowledge_hash_a != non_knowledge_hash_b
    ):
        raise ArmParityError(
            f"case={case.case_id} 两臂 non_knowledge_hash 不一致: "
            f"{non_knowledge_hash_a} != {non_knowledge_hash_b}"
        )

    if context_status == "missing":
        status = "unpaired_missing"
    elif context_status == "fault":
        status = "unpaired_fault"
    elif not (outcome_a.parsed and outcome_b.parsed) or not _has_common_score(outcome_a, outcome_b):
        status = "unscorable"
    else:
        status = "paired"

    return PairedOutcome(
        case=case,
        A=outcome_a,
        B=outcome_b,
        status=status,
        context_status=context_status,
        non_knowledge_hash_a=non_knowledge_hash_a,
        non_knowledge_hash_b=non_knowledge_hash_b,
        knowledge_render_hash_a=knowledge_render_hash_a,
        knowledge_render_hash_b=knowledge_render_hash_b,
    )


def compute_pair_deltas(
    outcomes: Sequence[PairedOutcome],
    metrics: Sequence[str] | None = None,
) -> list[PairDelta]:
    """仅对 status=='paired' 且双臂均有效评分的指标计算 B - A 差值。"""
    deltas: list[PairDelta] = []
    for outcome in outcomes:
        if outcome.status != "paired":
            continue
        keys = (
            list(metrics)
            if metrics is not None
            else sorted(set(outcome.A.scores).intersection(outcome.B.scores))
        )
        for metric in keys:
            val_a, val_b = outcome.A.scores.get(metric), outcome.B.scores.get(metric)
            if (
                val_a is None
                or val_b is None
                or not (math.isfinite(val_a) and math.isfinite(val_b))
            ):
                continue
            diff = val_b - val_a
            verdict = "up" if diff > 0 else ("down" if diff < 0 else "same")
            deltas.append(
                PairDelta(
                    case_id=outcome.case.case_id,
                    metric=metric,
                    a=val_a,
                    b=val_b,
                    delta=diff,
                    verdict=verdict,
                )
            )
    return deltas


def _count_failures(
    outcomes: Sequence[PairedOutcome],
    failure_overrides: Mapping[str, int] | None = None,
) -> FailureCounts:
    """统计 Spec §3.5 的八类失败与降级路径计数，避免同一事件双重计数。"""
    counts = dict.fromkeys(_FAILURE_KEYS, 0)
    for outcome in outcomes:
        if outcome.context_status in ("missing", "empty", "fault"):
            key = {"missing": "pairing_missing", "empty": "pc0a_empty", "fault": "pc0a_fault"}[
                outcome.context_status
            ]
            counts[key] += 1
        arms = (
            (outcome.A,)
            if outcome.context_status in ("missing", "fault")
            else (outcome.A, outcome.B)
        )
        for arm in arms:
            if not arm.parsed:
                counts["llm_parse_or_request_failure"] += 1
            if arm.legal is False or arm.failure_kind == "illegal_action":
                counts["illegal_action"] += 1
            if arm.failure_kind in counts and arm.failure_kind not in (
                "pc0a_fault",
                "illegal_action",
            ):
                counts[arm.failure_kind] += 1
    if failure_overrides:
        for key, value in failure_overrides.items():
            if key in counts:
                counts[key] += value
    return FailureCounts(**counts)


def _metric_names(
    outcomes: Sequence[PairedOutcome], primary_metrics: Sequence[str] | None
) -> list[str]:
    """确定汇总指标列表，保持确定顺序。"""
    if primary_metrics is not None:
        return list(primary_metrics)
    return sorted({k for o in outcomes for k in (*o.A.scores, *o.B.scores)})


def _summarize_stratum(
    stratum: str, outcomes: Sequence[PairedOutcome], metric_names: Sequence[str]
) -> StratifiedSummary:
    """汇总单个分层内的样本构成、排除计数与逐指标均值/升降计数。"""
    paired = [item for item in outcomes if item.status == "paired"]
    excluded_base = {
        "unpaired_missing": sum(item.status == "unpaired_missing" for item in outcomes),
        "unpaired_fault": sum(item.status == "unpaired_fault" for item in outcomes),
        "unscorable": sum(item.status == "unscorable" for item in outcomes),
    }
    metric_rows: list[MetricSummary] = []
    for metric in metric_names:
        deltas = compute_pair_deltas(paired, [metric])
        metric_rows.append(
            MetricSummary(
                metric=metric,
                paired_n=len(deltas),
                a_mean=sum(item.a for item in deltas) / len(deltas) if deltas else None,
                b_mean=sum(item.b for item in deltas) / len(deltas) if deltas else None,
                up=sum(item.verdict == "up" for item in deltas),
                same=sum(item.verdict == "same" for item in deltas),
                down=sum(item.verdict == "down" for item in deltas),
                excluded_counts={**excluded_base, "missing_metric": len(paired) - len(deltas)},
            )
        )
    return StratifiedSummary(
        stratum=stratum,
        total_cases=len(outcomes),
        paired_cases=len(paired),
        empty_b_cases=sum(item.context_status == "empty" for item in outcomes),
        unpaired_fault_cases=excluded_base["unpaired_fault"],
        unpaired_missing_cases=excluded_base["unpaired_missing"],
        unscorable_cases=excluded_base["unscorable"],
        metrics=metric_rows,
    )


def _stratum_buckets(outcomes: Sequence[PairedOutcome]) -> dict[str, list[PairedOutcome]]:
    """按 capability×split×scene/tag 切分，并将 B 臂 empty 上下文单列。"""
    buckets: dict[str, list[PairedOutcome]] = defaultdict(list)
    for item in outcomes:
        split = item.case.split or "unspecified"
        scene = item.case.scene or "unspecified"
        buckets[f"{item.case.capability}|split={split}|scene={scene}"].append(item)
        for tag in sorted(set(item.case.tags)):
            buckets[f"{item.case.capability}|split={split}|tag={tag}"].append(item)
        if item.context_status == "empty":
            buckets[f"{item.case.capability}|context_status=empty"].append(item)
    return buckets


def summarize_pairing(
    outcomes: Sequence[PairedOutcome],
    *,
    capability: Capability,
    inventory: Sequence[InventoryRow] = (),
    failure_overrides: Mapping[str, int] | None = None,
    uncovered_reasons: Sequence[str] = (),
    primary_metrics: Sequence[str] | None = None,
) -> PairingReport:
    """生成 PC0b-knowledge 结构化汇总报告；未配对与不可评分用例只进排除计数。"""
    assert all(item.case.capability == capability for item in outcomes), (
        "单个 PairingReport 不允许混合多个能力"
    )
    metric_names = _metric_names(outcomes, primary_metrics)
    overall = _summarize_stratum(f"{capability}|overall", outcomes, metric_names)
    buckets = _stratum_buckets(outcomes)
    strata = [_summarize_stratum(name, buckets[name], metric_names) for name in sorted(buckets)]
    deltas = compute_pair_deltas(outcomes, metric_names)
    excluded_cases = [
        (item.case.case_id, item.status) for item in outcomes if item.status != "paired"
    ]
    external_calls = sum(item.A.external_calls + item.B.external_calls for item in outcomes)
    fake_calls = sum(item.A.calls + item.B.calls for item in outcomes)
    return PairingReport(
        capability=capability,
        synthetic=any(item.case.synthetic for item in outcomes),
        external_call_count=external_calls,
        fake_call_count=fake_calls,
        inventory=list(inventory),
        failure_counts=_count_failures(outcomes, failure_overrides),
        overall=overall,
        strata=strata,
        deltas=deltas,
        excluded_cases=excluded_cases,
        uncovered_reasons=list(uncovered_reasons),
    )
