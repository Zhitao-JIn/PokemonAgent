"""Graphiti 探针的实验契约（spec §4）。

**这是实验形状，不是生产 Req**：不进 `pokemon_agent/`，不改 `MemoryStorePort`，
也不等同于 harness 的 recall hints。生产侧只保留一个查询入口 `recall` 与一个写口
`memorize`（2026-09-29 MCP 定案），本契约只为探针自己的可验性服务。

契约三件套用 assert 表达（AGENTS.md 三.4）：
- 前置条件由调用方保证（query 合法性、conditions 值全 str）；
- 后置条件由适配器承诺（返回集合 ⊆ 允许集合、不超过 limit、缺失与空串可区分）。
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field

# ---------------------------------------------------------------- 数据形状


class ProbeRecord(BaseModel):
    """一条原始记忆：正文 + 结构化载荷 + 身份元数据。"""

    record_id: str = Field(description="探针稳定 ID，前缀 `probe:`")
    metadata: dict[str, str] = Field(description="身份元数据，值一律字符串")
    payload: Any = Field(description="任意 JSON 值，存取后按规范化指纹比对")
    text: str = Field(default="", description="语义召回正文；空串表示不参与向量召回")


class ProbeQuery(BaseModel):
    """一次探针查询。三种模式互斥：`filter` 纯条件、`semantic` 语义、`graph` 关系。"""

    query_id: str
    mode: str = Field(description="filter | semantic | graph")
    query: str = Field(default="", description="语义查询正文；纯 filter 时必须为空")
    conditions: dict[str, str] = Field(
        default_factory=dict, description="AND-of-equalities；空表示全体记录"
    )
    limit: int | None = Field(default=None, description="None = 必须完整枚举或透明读完分页")
    as_of: datetime | None = Field(default=None, description="图的时间边界，半开区间 [start,end)")

    def model_post_init(self, __context: object) -> None:  # noqa: D105
        assert self.mode in ("filter", "semantic", "graph"), f"未知查询模式 {self.mode!r}"
        for key, value in self.conditions.items():
            assert isinstance(key, str) and isinstance(value, str), (
                "conditions 的键值必须都是 str（缺键与空串要能区分，空串只匹配空串）"
            )
        if self.mode == "filter":
            assert not self.query, "纯 filter 的 query 必须为空"
        if self.mode == "semantic":
            assert self.query, "semantic 的 query 非空"
            assert self.limit is None or self.limit >= 1, "semantic 的 limit 为 None 或正数"
        if self.limit is not None:
            assert self.limit >= 1, "limit 为 None 或正数"


class ProbeHit(BaseModel):
    """一条命中的原始记录（带分数）。"""

    record_id: str
    metadata: dict[str, str] = Field(default_factory=dict)
    payload: Any = Field(default=None)
    text: str = Field(default="")
    score: float | None = Field(default=None, description="纯 filter 为 None")


class ProbeFact(BaseModel):
    """一条关系：带有效区间与来源记录 ID。"""

    fact_id: str
    source: str
    target: str
    relation: str
    valid_from: datetime | None = Field(default=None)
    valid_to: datetime | None = Field(default=None)
    source_record_ids: list[str] = Field(default_factory=list)


class ProbeResult(BaseModel):
    """一次查询的结果。"""

    records: list[ProbeHit] = Field(default_factory=list)
    facts: list[ProbeFact] = Field(default_factory=list)
    timings: dict[str, float] = Field(default_factory=dict)
    backend_request_ref: str = Field(default="", description="底层调用证据的定位串")


# ---------------------------------------------------------------- 注入的 Port


@runtime_checkable
class ProbeStorePort(Protocol):
    """探针注入口。适配器实现它；生产 `MemoryStorePort` 不实现它（实验与生产分开）。"""

    def put(self, records: Sequence[ProbeRecord]) -> list[str]:
        """写入一批记录，返回后端 ID（与 record_id 的映射由探针另存）。

        前置：records 非空、record_id 唯一。
        后置：返回长度 == len(records)；同 record_id 同指纹重复写入幂等。
        """
        ...

    def get(self, record_id: str) -> ProbeRecord | None:
        """按探针 ID 读回原始记录。前置：record_id 非空。后置：命中则指纹一致，否则 None。"""
        ...

    def query(self, query: ProbeQuery) -> ProbeResult:
        """执行查询。

        前置：query 已通过自身契约校验。
        后置：len(records) <= limit（limit 非 None 时）；不返回范围外记录。
        """
        ...

    def snapshot(self, name: str) -> Path:
        """拍快照。后置：返回存在的归档路径。"""
        ...

    def restore(self, archive: str | Path) -> int:
        """恢复快照。后置：返回恢复条目数；S1 后缀零残留由探针侧核对。"""
        ...


__all__ = [
    "ProbeFact",
    "ProbeHit",
    "ProbeQuery",
    "ProbeRecord",
    "ProbeResult",
    "ProbeStorePort",
]
