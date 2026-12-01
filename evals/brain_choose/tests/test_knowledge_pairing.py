"""brain_choose 的 PC0b-knowledge 离线 Fake 配对管线与报告生成测试。"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from types import SimpleNamespace

import pytest

import evals.brain_choose.task as choose_task
from evals.brain_choose.compare import is_legal, matches
from evals.brain_choose.dataset import Case as InspectChooseCase
from evals.brain_choose.solver import ChooseRun, ProviderUnreachable, choose_case
from evals.common.knowledge_pairing import (
    ArmOutcome,
    ContextArm,
    KnowledgeAtomHit,
    KnowledgeContext,
    PairedCaseRef,
    PairedOutcome,
    PairingReport,
    apply_context_arm,
    build_knowledge_context,
    evaluate_paired_outcome,
    join_case_contexts,
    non_knowledge_hash,
    render_knowledge,
    scan_brain_calls_inventory,
    summarize_pairing,
    write_markdown_report,
)
from evals.dataset.brain_calls.dataset_contract import Criterion, ReferenceCase
from evals.dataset.brain_choose import ActionMatcher, ChooseCase
from pokemon_agent.brain.interface import Action, Goal
from pokemon_agent.errors import MaxRetriesExceeded
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceReq,
    FromHarnessToBrainToolChooseOnceResp,
    ModelCall,
)
from pokemon_agent.world import ActionSpace, FrameObservation


class RecordingFakeChooser:
    """离线假 chooser：记录全部收到的请求，依据 knowledge 差异返回预设结局。"""

    def __init__(self, outcomes: Mapping[tuple[str, bool], Action | Exception]) -> None:
        self.outcomes = dict(outcomes)
        self.requests: list[FromHarnessToBrainToolChooseOnceReq] = []
        self.fake_calls, self.external_calls = 0, 0

    def choose(
        self, req: FromHarnessToBrainToolChooseOnceReq
    ) -> FromHarnessToBrainToolChooseOnceResp:
        """按 goal 与是否携带 knowledge 返回预设动作或抛出异常，零外部请求。"""
        self.requests.append(req)
        self.fake_calls += 1
        outcome = self.outcomes[(req.goals[-1].goal, bool(req.knowledge.strip()))]
        if isinstance(outcome, Exception):
            raise outcome
        return FromHarnessToBrainToolChooseOnceResp(action=outcome, calls=[ModelCall()])


def _make_choose_case(case_id: str, *, scene: str = "walk") -> ChooseCase:
    """构造标明 synthetic 的 choose 测试用例。"""
    space = ActionSpace(names=["up", "down", "a"], mask={"up": True, "down": True, "a": False})
    obs = FrameObservation(facts={"map": "pallet_town", "synthetic": True}, step=1, scene=scene)
    request = FromHarnessToBrainToolChooseOnceReq(
        goals=[Goal(goal=case_id, success_criteria="选出合理单步动作")],
        obs=obs,
        space=space,
        memories=[],
        knowledge="stale-knowledge-should-be-replaced",
    )
    return ChooseCase(
        case_id=case_id,
        request=request,
        acceptable=[ActionMatcher(key="up")],
        scene=scene,
        tags=["read_screen"],
        source="frame",
        label_source="human",
        label_note="synthetic fake case",
        origin="synthetic",
    )


def _top5_hits(prefix: str) -> list[KnowledgeAtomHit]:
    """生成固定顺序的 top-5 静态知识原子。"""
    return [
        KnowledgeAtomHit(
            rank=i, atom_uuid=f"{prefix}-uuid-{i}", title=f"{prefix} 规则 {i}", text=f"正文 {i}"
        )
        for i in range(1, 6)
    ]


def _score_choose_run(case: ChooseCase, arm: ContextArm, run: ChooseRun) -> ArmOutcome:
    """将 choose_case 运行结果转为 ArmOutcome（含 parsed / legal / acceptable）。"""
    if run.action is None:
        return ArmOutcome(
            arm=arm,
            parsed=False,
            legal=None,
            scores={"acceptable": None, "parsed": 0.0, "legal": None},
            failure=run.failure,
            failure_kind="parse_failure",
            calls=len(run.calls),
        )
    legal = is_legal(run.action, case.request.space)
    acceptable = 1.0 if matches(run.action, case.acceptable) else 0.0
    return ArmOutcome(
        arm=arm,
        parsed=True,
        legal=legal,
        scores={"acceptable": acceptable, "parsed": 1.0, "legal": 1.0 if legal else 0.0},
        failure_kind=None if legal else "illegal_action",
        calls=len(run.calls),
    )


def _synthetic_fixture() -> tuple[
    list[ChooseCase], list[PairedCaseRef], dict[str, KnowledgeContext], RecordingFakeChooser
]:
    """构造覆盖增益/退化/持平/empty/fault/missing/parse/illegal 的 synthetic 夹具。"""
    specs = [
        ("synth_gain", "ok", "gain"),
        ("synth_regress", "ok", "regress"),
        ("synth_tie", "ok", "tie"),
        ("synth_empty", "empty", ""),
        ("synth_fault", "fault", ""),
        ("synth_missing", "missing", ""),
        ("synth_parse_fail", "ok", "parse"),
        ("synth_illegal", "ok", "illegal"),
    ]
    cases = [_make_choose_case(name) for name, _, _ in specs]
    refs = [
        PairedCaseRef(
            case_id=c.case_id,
            capability="choose",
            query_id=f"q-{c.case_id}",
            split="synthetic",
            scene=str(c.scene),
            tags=list(c.tags),
            synthetic=True,
        )
        for c in cases
    ]
    contexts = {
        f"q-{name}": build_knowledge_context(
            f"q-{name}",
            _top5_hits(prefix) if status == "ok" else [],
            "choose",
            status="empty" if status == "empty" else ("fault" if status == "fault" else "ok"),
            retrieval_fingerprint=f"fp-{name}",
        )
        for name, status, prefix in specs
        if status != "missing"
    }
    parse_err = MaxRetriesExceeded(
        1, "bad JSON", [ModelCall(error_kind="ParseFailure", error="bad JSON")]
    )
    chooser = RecordingFakeChooser(
        {
            ("synth_gain", False): Action(key="down"),
            ("synth_gain", True): Action(key="up"),
            ("synth_regress", False): Action(key="up"),
            ("synth_regress", True): Action(key="down"),
            ("synth_tie", False): Action(key="up"),
            ("synth_tie", True): Action(key="up"),
            ("synth_empty", False): Action(key="up"),
            ("synth_fault", False): Action(key="up"),
            ("synth_missing", False): Action(key="up"),
            ("synth_parse_fail", False): Action(key="up"),
            ("synth_parse_fail", True): parse_err,
            ("synth_illegal", False): Action(key="up"),
            ("synth_illegal", True): Action(key="a"),
        }
    )
    return cases, refs, contexts, chooser


def _evaluate_one_pair(
    case: ChooseCase,
    ref: PairedCaseRef,
    ctx: KnowledgeContext | None,
    chooser: RecordingFakeChooser,
) -> PairedOutcome:
    """运行单条用例的两臂 Fake 评测并校验 non_knowledge_hash 对齐。"""
    out_a = _score_choose_run(
        case, "A_none", choose_case(case, chooser, context_arm="A_none", knowledge_context=ctx)
    )
    h_a = non_knowledge_hash(apply_context_arm(case.request, "A_none", ctx, "choose"))
    if ctx is None or ctx.status == "fault":
        c_stat = "missing" if ctx is None else "fault"
        b_fail = ArmOutcome(
            arm="B_atoms",
            parsed=False,
            failure="missing pairing" if ctx is None else "pc0a fault",
            failure_kind=None if ctx is None else "pc0a_fault",
        )
        return evaluate_paired_outcome(
            ref,
            out_a,
            b_fail,
            context_status=c_stat,
            non_knowledge_hash_a=h_a,
            non_knowledge_hash_b=h_a,
        )
    out_b = _score_choose_run(
        case, "B_atoms", choose_case(case, chooser, context_arm="B_atoms", knowledge_context=ctx)
    )
    h_b = non_knowledge_hash(apply_context_arm(case.request, "B_atoms", ctx, "choose"))
    return evaluate_paired_outcome(
        ref,
        out_a,
        out_b,
        context_status=ctx.status,
        non_knowledge_hash_a=h_a,
        non_knowledge_hash_b=h_b,
        knowledge_render_hash_b=ctx.render_hash,
    )


def run_synthetic_choose_pipeline() -> tuple[PairingReport, RecordingFakeChooser]:
    """执行全离线 Fake 配对管线并生成结构化 PairingReport。"""
    cases, refs, contexts, chooser = _synthetic_fixture()
    joined = join_case_contexts(refs, contexts)
    outcomes = [
        _evaluate_one_pair(c, r, joined[c.case_id], chooser)
        for c, r in zip(cases, refs, strict=True)
    ]
    reasons = [
        "brain_calls v1 / v20261020_1846 全能力缺少 manifest.json / inputs.jsonl / "
        "references.jsonl（可加载 0）。",
        "依据 POK-46 用户裁决 C：不恢复历史冻结数据，CP2 仅以 synthetic Fake 验证配对契约。",
        "plan / decompose 盘点门未通过（0 case），条件项未启用。",
    ]
    report = summarize_pairing(
        outcomes,
        capability="choose",
        inventory=scan_brain_calls_inventory(),
        primary_metrics=["acceptable", "parsed", "legal"],
        uncovered_reasons=reasons,
    )
    return report, chooser


def test_fake_choose_pairing_pipeline_end_to_end(tmp_path: Path) -> None:
    """验证 Fake choose 配对：增益/退化/持平、哈希相等、异常分流与零外部调用。"""
    report, chooser = run_synthetic_choose_pipeline()
    assert chooser.external_calls == 0 and report.external_call_count == 0
    assert report.fake_call_count == chooser.fake_calls == 14 and report.synthetic is True
    assert (report.overall.total_cases, report.overall.paired_cases) == (8, 5)
    assert (report.overall.empty_b_cases, report.overall.unpaired_fault_cases) == (1, 1)
    assert (report.overall.unpaired_missing_cases, report.overall.unscorable_cases) == (1, 1)
    acceptable = {d.case_id: d.verdict for d in report.deltas if d.metric == "acceptable"}
    assert acceptable == {
        "synth_gain": "up",
        "synth_regress": "down",
        "synth_tie": "same",
        "synth_empty": "same",
        "synth_illegal": "down",
    }
    fc = report.failure_counts
    assert (fc.pairing_missing, fc.pc0a_empty, fc.pc0a_fault) == (1, 1, 1)
    assert (fc.llm_parse_or_request_failure, fc.illegal_action) == (1, 1)
    text = write_markdown_report(report, tmp_path / "971-pc0b.md").read_text(encoding="utf-8")
    assert "PC0b-knowledge" in text and "external_call_count" in text and "未覆盖及原因" in text


def test_choose_solver_default_unchanged_and_context_arm_parity() -> None:
    """context_arm=None 保持原请求不变；A_none 与 B_atoms 仅差 top-5 知识渲染。"""
    case, hits = _make_choose_case("synth_parity"), _top5_hits("parity")
    ctx = build_knowledge_context("q-parity", hits, "choose", retrieval_fingerprint="fp-parity")
    chooser = RecordingFakeChooser(
        {("synth_parity", True): Action(key="up"), ("synth_parity", False): Action(key="down")}
    )
    assert choose_case(case, chooser).action == Action(key="up")
    assert choose_case(case, chooser, context_arm="A_none", knowledge_context=ctx).action == Action(
        key="down"
    )
    assert choose_case(
        case, chooser, context_arm="B_atoms", knowledge_context=ctx
    ).action == Action(key="up")
    assert chooser.requests[0].knowledge == "stale-knowledge-should-be-replaced"
    assert chooser.requests[1].knowledge == ""
    assert chooser.requests[2].knowledge == render_knowledge(hits, "choose")
    assert non_knowledge_hash(chooser.requests[1]) == non_knowledge_hash(chooser.requests[2])
    err = MaxRetriesExceeded(1, "offline", [ModelCall(error_kind="ToolTimeout", error="offline")])
    with pytest.raises(ProviderUnreachable):
        choose_case(
            case, RecordingFakeChooser({("synth_parity", False): err}), context_arm="A_none"
        )


def test_brain_choose_task_respects_context_arm_without_changing_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Inspect Task 入口默认不变；指定 context_arm 时只替换 Sample 请求的 knowledge。"""
    base, hits = _make_choose_case("synth_task"), _top5_hits("task")
    ref = ReferenceCase(
        case_id=base.case_id,
        evaluation="mechanical",
        criteria=[Criterion(name="legal", instruction="合法动作", evidence=["synthetic"])],
        constraints={},
        evidence=["synthetic"],
    )
    inspect_case = InspectChooseCase(case_id=base.case_id, request=base.request, reference=ref)
    ctx = build_knowledge_context("q-task", hits, "choose", retrieval_fingerprint="fp-task")
    monkeypatch.setattr(choose_task, "load_env_file", lambda: None)
    cfg = {"models": {"text_model": "fake"}, "evaluation_models": {"result_grader": None}}
    monkeypatch.setattr(choose_task, "load_config", lambda: cfg)
    monkeypatch.setattr(choose_task, "resolve_grader", lambda c, o: None)
    monkeypatch.setattr(choose_task, "load", lambda v: [inspect_case])
    monkeypatch.setattr(choose_task, "choose_solver", lambda m: SimpleNamespace())

    t_def = choose_task.brain_choose(version="synthetic")
    t_a = choose_task.brain_choose(version="synthetic", context_arm="A_none")
    t_b = choose_task.brain_choose(
        version="synthetic", context_arm="B_atoms", knowledge_contexts={"synth_task": ctx}
    )
    assert "context_arm" not in t_def.metadata
    assert t_a.metadata["context_arm"] == "A_none" and t_b.metadata["context_arm"] == "B_atoms"
    reqs = [
        FromHarnessToBrainToolChooseOnceReq.model_validate(t.dataset[0].metadata["case"]["request"])
        for t in (t_def, t_a, t_b)
    ]
    assert reqs[0].knowledge == "stale-knowledge-should-be-replaced"
    assert reqs[1].knowledge == "" and reqs[2].knowledge == render_knowledge(hits, "choose")
    assert non_knowledge_hash(reqs[1]) == non_knowledge_hash(reqs[2])
