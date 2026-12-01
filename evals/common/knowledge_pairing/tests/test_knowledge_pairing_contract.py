"""knowledge_pairing 模型契约、固定渲染与非知识哈希一致性测试。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from evals.common.knowledge_pairing import (
    ArmOutcome,
    ArmParityError,
    FingerprintMismatchError,
    KnowledgeAtomHit,
    KnowledgeContext,
    KnowledgeRenderError,
    PairedCaseRef,
    apply_context_arm,
    build_knowledge_context,
    evaluate_paired_outcome,
    join_case_contexts,
    non_knowledge_hash,
    render_knowledge,
    verify_arm_parity,
)
from pokemon_agent.brain.interface import Goal
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceReq,
    FromHarnessToBrainToolDecomposeReq,
    FromHarnessToBrainToolPlanOnceReq,
)
from pokemon_agent.world import ActionSpace, FrameObservation


def _sample_hits(count: int = 5) -> list[KnowledgeAtomHit]:
    """构造指定数量的有序静态知识原子命中样例。"""
    return [
        KnowledgeAtomHit(
            rank=index,
            atom_uuid=f"atom-{index}",
            title=f"知识标题 {index}",
            text=f"知识正文第 {index} 条。",
        )
        for index in range(1, count + 1)
    ]


def _choose_request(knowledge: str = "stale") -> FromHarnessToBrainToolChooseOnceReq:
    """构造最小 choose 请求信封，仅用于验证渲染与哈希隔离。"""
    return FromHarnessToBrainToolChooseOnceReq(
        goals=[Goal(goal="前往常磐市", success_criteria="到达常磐市")],
        obs=FrameObservation(facts={"map": "pallet_town"}, step=1, scene="walk"),
        space=ActionSpace(names=["up", "down"], mask={"up": True, "down": True}),
        memories=[],
        knowledge=knowledge,
    )


def _plan_request() -> FromHarnessToBrainToolPlanOnceReq:
    """构造最小 plan 请求信封，验证 list[str] 渲染接口。"""
    return FromHarnessToBrainToolPlanOnceReq(
        run_goal=Goal(goal="测试目标", success_criteria="完成"),
        run_id="synthetic-run",
        plan=[],
        max_push=2,
        knowledge=["old"],
    )


def _decompose_request() -> FromHarnessToBrainToolDecomposeReq:
    """构造最小 decompose 请求信封，验证 list[str] 渲染接口。"""
    return FromHarnessToBrainToolDecomposeReq(
        goal=Goal(goal="测试局", success_criteria="完成"),
        observation=FrameObservation(facts={"map": "pallet_town"}, step=0, scene="walk"),
        max_tasks=2,
        knowledge=["old"],
    )


def test_render_knowledge_fixed_top5_and_non_knowledge_hash_parity() -> None:
    """B_atoms 渲染固定 top-5 模板且两臂 non_knowledge_hash 逐字节相等。"""
    hits = _sample_hits(5)
    context = build_knowledge_context(
        "q-1", hits, "choose", status="ok", retrieval_fingerprint="fp-1"
    )
    base_req = _choose_request("preexisting")

    req_a = apply_context_arm(base_req, "A_none", context, "choose")
    req_b = apply_context_arm(base_req, "B_atoms", context, "choose")

    assert req_a.knowledge == ""
    assert req_b.knowledge == render_knowledge(hits, "choose")
    assert "[#1] 知识标题 1 (uuid=atom-1)" in req_b.knowledge
    assert "[#5] 知识标题 5 (uuid=atom-5)" in req_b.knowledge
    assert non_knowledge_hash(req_a) == non_knowledge_hash(req_b)
    verify_arm_parity(req_a, req_b)

    plan_rendered = render_knowledge(hits, "plan")
    decompose_rendered = render_knowledge(hits, "decompose")
    assert isinstance(plan_rendered, list) and len(plan_rendered) == 5
    assert decompose_rendered == plan_rendered
    assert apply_context_arm(_plan_request(), "A_none", None, "plan").knowledge == []
    assert apply_context_arm(_decompose_request(), "A_none", None, "decompose").knowledge == []


def test_render_knowledge_rejects_oversize_without_truncation() -> None:
    """超长知识正文显式抛出 KnowledgeRenderError，绝不静默裁剪。"""
    hits = [KnowledgeAtomHit(rank=1, atom_uuid="atom-long", title="超长原子", text="x" * 200)]
    with pytest.raises(KnowledgeRenderError, match="禁止静默裁剪"):
        render_knowledge(hits, "choose", max_chars=50)


def test_context_validation_and_fault_never_collapses_to_empty() -> None:
    """fault 上下文禁止折算为空上下文；无效 hits 数量或顺序均被拒绝。"""
    fault_ctx = build_knowledge_context(
        "q-fault", [], "choose", status="fault", retrieval_fingerprint="fp-fault"
    )
    with pytest.raises(KnowledgeRenderError, match="fault"):
        apply_context_arm(_choose_request(), "B_atoms", fault_ctx, "choose")

    with pytest.raises(ValidationError):
        KnowledgeContext(
            query_id="q-bad",
            hits=_sample_hits(2),
            status="empty",
            retrieval_fingerprint="fp",
            render_hash="",
        )

    with pytest.raises(ValidationError):
        KnowledgeContext(
            query_id="q-order",
            hits=list(reversed(_sample_hits(2))),
            status="ok",
            retrieval_fingerprint="fp",
            render_hash="",
        )


def test_fingerprint_mismatch_stops_immediately() -> None:
    """检索指纹或 render_hash 不符时立即抛 FingerprintMismatchError。"""
    ref = PairedCaseRef(case_id="c1", capability="choose", query_id="q1", synthetic=True)
    ctx = build_knowledge_context(
        "q1", _sample_hits(1), "choose", retrieval_fingerprint="fp-actual"
    )

    with pytest.raises(FingerprintMismatchError):
        join_case_contexts([ref], {"q1": ctx}, expected_fingerprints={"q1": "fp-expected"})

    tampered = ctx.model_copy(update={"render_hash": "0" * 64})
    with pytest.raises(FingerprintMismatchError):
        apply_context_arm(_choose_request(), "B_atoms", tampered, "choose")


def test_arm_parity_mismatch_raises_error() -> None:
    """若两臂在 knowledge 之外字段不同，evaluate_paired_outcome 必须拒绝。"""
    ref = PairedCaseRef(case_id="c1", capability="choose", query_id="q1", synthetic=True)
    out_a = ArmOutcome(arm="A_none", parsed=True, legal=True, scores={"acceptable": 1.0}, calls=1)
    out_b = ArmOutcome(arm="B_atoms", parsed=True, legal=True, scores={"acceptable": 1.0}, calls=1)

    with pytest.raises(ArmParityError):
        evaluate_paired_outcome(
            ref,
            out_a,
            out_b,
            context_status="ok",
            non_knowledge_hash_a="hash-a",
            non_knowledge_hash_b="hash-b",
        )
    with pytest.raises(ArmParityError):
        verify_arm_parity(
            _choose_request("a"),
            _choose_request("b").model_copy(update={"memories": []})
            if False
            else FromHarnessToBrainToolChooseOnceReq(
                goals=[Goal(goal="另一目标", success_criteria="到达")],
                obs=FrameObservation(facts={"map": "pallet_town"}, step=1, scene="walk"),
                space=ActionSpace(names=["up", "down"], mask={"up": True, "down": True}),
                memories=[],
            ),
        )
