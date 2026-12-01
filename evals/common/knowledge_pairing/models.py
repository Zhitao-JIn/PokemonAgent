"""PC0b-knowledge 跨能力配对测评的 Pydantic 数据契约与具名异常。"""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Capability = Literal["choose", "plan", "decompose"]
ContextArm = Literal["A_none", "B_atoms"]
KnowledgeStatus = Literal["ok", "empty", "fault"]
PairedStatus = Literal["paired", "unpaired_fault", "unpaired_missing", "unscorable"]
DeltaVerdict = Literal["up", "same", "down"]


class KnowledgePairingError(Exception):
    """知识上下文配对管线错误根类型。"""


class KnowledgeRenderError(KnowledgePairingError):
    """知识原子渲染无效、超长或上下文损坏。"""


class ArmParityError(KnowledgePairingError):
    """A/B 两臂在 knowledge 之外的请求字段不一致。"""


class FingerprintMismatchError(KnowledgePairingError):
    """数据集清单或检索指纹不匹配；命中时立即停止且不重标。"""


class KnowledgeAtomHit(BaseModel):
    """单条排序后的静态知识原子命中记录。"""

    model_config = ConfigDict(extra="forbid")

    rank: int = Field(ge=1)
    atom_uuid: str = Field(min_length=1)
    title: str = Field(min_length=1)
    text: str = Field(min_length=1)


class KnowledgeContext(BaseModel):
    """一条冻结或合成 query 对应的 top-5 知识上下文与指纹。"""

    model_config = ConfigDict(extra="forbid")

    query_id: str = Field(min_length=1)
    hits: list[KnowledgeAtomHit] = Field(default_factory=list, max_length=5)
    status: KnowledgeStatus
    retrieval_fingerprint: str
    render_hash: str

    @model_validator(mode="after")
    def validate_hits_and_status(self) -> KnowledgeContext:
        """确保状态与命中列表一致、rank 严格递增且原子 UUID 不重复。"""
        if self.status == "ok" and not self.hits:
            raise ValueError("status='ok' 时 hits 不能为空")
        if self.status in ("empty", "fault") and self.hits:
            raise ValueError(f"status='{self.status}' 时 hits 必须为空")
        ranks = [hit.rank for hit in self.hits]
        if ranks != sorted(ranks) or len(set(ranks)) != len(ranks):
            raise ValueError("hits 必须按 rank 严格递增排列")
        uuids = [hit.atom_uuid for hit in self.hits]
        if len(set(uuids)) != len(uuids):
            raise ValueError("hits 中的 atom_uuid 不允许重复")
        return self


class PairedCaseRef(BaseModel):
    """单条待配对用例与知识 query 的索引关系及分层标签。"""

    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(min_length=1)
    capability: Capability
    query_id: str = Field(min_length=1)
    split: str = ""
    scene: str = ""
    tags: list[str] = Field(default_factory=list)
    synthetic: bool = False


class ArmOutcome(BaseModel):
    """单臂单次执行结果与调用计数。"""

    model_config = ConfigDict(extra="forbid")

    arm: ContextArm
    parsed: bool
    legal: bool | None = None
    scores: dict[str, float | None] = Field(default_factory=dict)
    failure: str | None = None
    failure_kind: str | None = None
    calls: int = Field(default=0, ge=0)
    external_calls: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_scores(self) -> ArmOutcome:
        """拒绝 NaN 或无穷大分数，保证指标均值计算确定。"""
        for name, value in self.scores.items():
            if value is not None and not math.isfinite(value):
                raise ValueError(f"score '{name}' 必须为有限数值或 None")
        return self


class PairedOutcome(BaseModel):
    """同一用例在 A_none 与 B_atoms 两臂下的配对结果与隔离校验摘要。"""

    model_config = ConfigDict(extra="forbid")

    case: PairedCaseRef
    A: ArmOutcome
    B: ArmOutcome
    status: PairedStatus
    context_status: Literal["ok", "empty", "fault", "missing"] = "ok"
    non_knowledge_hash_a: str = ""
    non_knowledge_hash_b: str = ""
    knowledge_render_hash_a: str = ""
    knowledge_render_hash_b: str = ""

    @model_validator(mode="after")
    def validate_arms(self) -> PairedOutcome:
        """验证两臂标识正确，且可配对样本满足解析与非知识哈希一致约束。"""
        if self.A.arm != "A_none":
            raise ValueError("A 臂 arm 必须为 A_none")
        if self.B.arm != "B_atoms":
            raise ValueError("B 臂 arm 必须为 B_atoms")
        if (
            self.non_knowledge_hash_a
            and self.non_knowledge_hash_b
            and self.non_knowledge_hash_a != self.non_knowledge_hash_b
        ):
            raise ValueError("两臂 non_knowledge_hash 不一致")
        if self.status == "paired" and not (self.A.parsed and self.B.parsed):
            raise ValueError("status='paired' 要求两臂均 parsed=True")
        return self


class PairDelta(BaseModel):
    """可配对样本在单一指标上的 B - A 差值及方向判定。"""

    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(min_length=1)
    metric: str = Field(min_length=1)
    a: float
    b: float
    delta: float
    verdict: DeltaVerdict

    @model_validator(mode="after")
    def validate_delta(self) -> PairDelta:
        """校验 delta == b - a 且 verdict 与符号一致。"""
        expected_delta = self.b - self.a
        if not math.isclose(self.delta, expected_delta, rel_tol=1e-9, abs_tol=1e-12):
            raise ValueError("delta 必须等于 b - a")
        expected_verdict: DeltaVerdict = (
            "up" if self.delta > 0 else ("down" if self.delta < 0 else "same")
        )
        if self.verdict != expected_verdict:
            raise ValueError(f"verdict 应为 {expected_verdict}")
        return self


class InventoryRow(BaseModel):
    """brain_calls 盘点门单行记录。"""

    model_config = ConfigDict(extra="forbid")

    dataset_version: str = Field(min_length=1)
    capability: Literal["choose", "plan", "decompose", "judge", "summary"]
    manifest_present: bool
    inputs_present: bool
    references_present: bool
    loadable_cases: int | None = None
    non_empty_knowledge_cases: int | None = None
    status: str = Field(min_length=1)
    note: str = ""


class FailureCounts(BaseModel):
    """Spec §3.5 规定的八类失败与降级计数。"""

    model_config = ConfigDict(extra="forbid")

    pairing_missing: int = Field(default=0, ge=0)
    pc0a_empty: int = Field(default=0, ge=0)
    pc0a_fault: int = Field(default=0, ge=0)
    render_or_hash_mismatch: int = Field(default=0, ge=0)
    llm_parse_or_request_failure: int = Field(default=0, ge=0)
    illegal_action: int = Field(default=0, ge=0)
    grader_absent_or_uncertain: int = Field(default=0, ge=0)
    version_or_fingerprint_mismatch: int = Field(default=0, ge=0)


class MetricSummary(BaseModel):
    """单个指标在配对分母内的汇总计数与均值。"""

    model_config = ConfigDict(extra="forbid")

    metric: str = Field(min_length=1)
    paired_n: int = Field(ge=0)
    a_mean: float | None = None
    b_mean: float | None = None
    up: int = Field(ge=0)
    same: int = Field(ge=0)
    down: int = Field(ge=0)
    excluded_counts: dict[str, int] = Field(default_factory=dict)


class StratifiedSummary(BaseModel):
    """单层（总览或能力×split×scene/tag）配对结果汇总。"""

    model_config = ConfigDict(extra="forbid")

    stratum: str = Field(min_length=1)
    total_cases: int = Field(ge=0)
    paired_cases: int = Field(ge=0)
    empty_b_cases: int = Field(ge=0)
    unpaired_fault_cases: int = Field(ge=0)
    unpaired_missing_cases: int = Field(ge=0)
    unscorable_cases: int = Field(ge=0)
    metrics: list[MetricSummary] = Field(default_factory=list)


class PairingReport(BaseModel):
    """PC0b-knowledge 单个能力的完整结构化评测报告。"""

    model_config = ConfigDict(extra="forbid")

    experiment_name: str = "PC0b-knowledge"
    capability: Capability
    synthetic: bool
    external_call_count: int = Field(ge=0)
    fake_call_count: int = Field(ge=0)
    inventory: list[InventoryRow] = Field(default_factory=list)
    failure_counts: FailureCounts
    overall: StratifiedSummary
    strata: list[StratifiedSummary] = Field(default_factory=list)
    deltas: list[PairDelta] = Field(default_factory=list)
    excluded_cases: list[tuple[str, str]] = Field(default_factory=list)
    uncovered_reasons: list[str] = Field(default_factory=list)
