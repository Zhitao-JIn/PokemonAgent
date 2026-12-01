"""固定顺序与固定模板渲染静态知识原子，并校验两臂非知识字段字节级一致。"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from typing import TypeVar

from pydantic import BaseModel

from .models import (
    Capability,
    ContextArm,
    FingerprintMismatchError,
    KnowledgeAtomHit,
    KnowledgeContext,
    KnowledgeRenderError,
    KnowledgeStatus,
)

RequestT = TypeVar("RequestT", bound=BaseModel)
DEFAULT_MAX_KNOWLEDGE_CHARS = 12000


def _format_hit(hit: KnowledgeAtomHit) -> str:
    """将单条原子渲染为固定结构段落；不裁剪正文。"""
    return f"[#{hit.rank}] {hit.title} (uuid={hit.atom_uuid})\n{hit.text}"


def render_knowledge(
    hits: Sequence[KnowledgeAtomHit],
    capability: Capability,
    *,
    max_chars: int = DEFAULT_MAX_KNOWLEDGE_CHARS,
) -> str | list[str]:
    """按固定模板与顺序渲染最多 5 条知识原子；超长显式报错而不静默截断。

    契约：调用方保证 capability 合法且 max_chars > 0；返回 str（choose）或
    list[str]（plan/decompose）；hits 超 5 条、rank 非严格递增、UUID 重复或总字符
    超出 max_chars 时抛出 KnowledgeRenderError。
    """
    assert capability in ("choose", "plan", "decompose"), f"不支持的能力: {capability}"
    assert max_chars > 0, "max_chars 必须为正整数"

    if len(hits) > 5:
        raise KnowledgeRenderError(f"知识原子最多 5 条，收到 {len(hits)} 条")
    ranks = [hit.rank for hit in hits]
    if ranks != sorted(ranks) or len(set(ranks)) != len(ranks):
        raise KnowledgeRenderError("知识原子必须按 rank 严格递增排列")
    uuids = [hit.atom_uuid for hit in hits]
    if len(set(uuids)) != len(uuids):
        raise KnowledgeRenderError("知识原子存在重复 atom_uuid")

    entries = [_format_hit(hit) for hit in hits]
    if capability == "choose":
        rendered: str | list[str] = "\n\n".join(entries)
        total_chars = len(rendered)
    else:
        rendered = entries
        total_chars = sum(len(entry) for entry in entries)

    if total_chars > max_chars:
        raise KnowledgeRenderError(
            f"知识上下文长度 {total_chars} 超过上限 {max_chars}，禁止静默裁剪"
        )
    return rendered


def compute_render_hash(rendered: str | Sequence[str]) -> str:
    """计算渲染结果的规范化 SHA-256 摘要，保证两臂比对与缓存可复核。"""
    payload: str | list[str] = rendered if isinstance(rendered, str) else list(rendered)
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_knowledge_context(
    query_id: str,
    hits: Sequence[KnowledgeAtomHit],
    capability: Capability,
    *,
    status: KnowledgeStatus = "ok",
    retrieval_fingerprint: str = "",
    max_chars: int = DEFAULT_MAX_KNOWLEDGE_CHARS,
) -> KnowledgeContext:
    """构造带固定 render_hash 的 KnowledgeContext；fault 与 empty 不混同。"""
    if status in ("empty", "fault") and hits:
        raise KnowledgeRenderError(f"status='{status}' 不允许携带非空 hits")
    rendered = render_knowledge(hits, capability, max_chars=max_chars)
    render_hash = "" if status == "fault" else compute_render_hash(rendered)
    return KnowledgeContext(
        query_id=query_id,
        hits=list(hits),
        status=status,
        retrieval_fingerprint=retrieval_fingerprint,
        render_hash=render_hash,
    )


def non_knowledge_hash(request: BaseModel) -> str:
    """对请求除 knowledge 外的所有字段做规范 JSON SHA-256，校验两臂严格对齐。

    契约：调用方保证 request 模型存在 knowledge 字段。
    """
    assert "knowledge" in type(request).model_fields, "请求模型缺少 knowledge 字段"
    payload = request.model_dump(mode="json")
    payload.pop("knowledge")
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


def apply_context_arm(
    request: RequestT,
    arm: ContextArm,
    context: KnowledgeContext | None,
    capability: Capability,
    *,
    max_chars: int = DEFAULT_MAX_KNOWLEDGE_CHARS,
) -> RequestT:
    """只替换请求信封的 knowledge 字段，保证其余字段哈希逐字节不变。

    契约：调用方保证 request 拥有 knowledge 字段；A_none 清空 knowledge，B_atoms
    要求提供非 fault 的 context 且 render_hash 一致。出口断言 non_knowledge_hash 不变。
    """
    assert "knowledge" in type(request).model_fields, "请求模型缺少 knowledge 字段"
    before_hash = non_knowledge_hash(request)
    empty_value: str | list[str] = "" if capability == "choose" else []

    if arm == "A_none":
        patched = request.model_copy(update={"knowledge": empty_value})
    else:
        if context is None:
            raise KnowledgeRenderError("B_atoms 臂缺少 KnowledgeContext")
        if context.status == "fault":
            raise KnowledgeRenderError(
                f"query_id={context.query_id} 状态为 fault，禁止折算为空上下文"
            )
        rendered = render_knowledge(context.hits, capability, max_chars=max_chars)
        actual_hash = compute_render_hash(rendered)
        if context.render_hash and context.render_hash != actual_hash:
            raise FingerprintMismatchError(
                f"query_id={context.query_id} render_hash 不匹配: "
                f"{context.render_hash} != {actual_hash}"
            )
        patched = request.model_copy(update={"knowledge": rendered})

    assert non_knowledge_hash(patched) == before_hash, "修改 knowledge 不得改变非知识字段哈希"
    return patched
