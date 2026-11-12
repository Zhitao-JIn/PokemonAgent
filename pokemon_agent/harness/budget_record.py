"""预算收紧与跳过的记账；不调用模型或人审。"""

from __future__ import annotations

from typing import Any

from pokemon_agent.direct.interface import TraceToolPort
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendBudgetReq,
    TraceMeta,
)


def budget_meta(state: Any, layer: str, source: str) -> TraceMeta:  # noqa: ANN401
    """按三层账面位置返回四个调用方标签。"""
    return {
        "source": f"{layer}.{source}",
        "episode_id": state.run_id if layer == "run" else state.episode_id,
        "task_id": state.run_id if layer == "run" else state.task_id if layer == "task" else "",
        "step": state.step + 1,
    }


def record_budget(
    trace: TraceToolPort,
    meta: TraceMeta,
    kind: TraceKind,
    *,
    reason: str,
    node: str,
) -> None:
    """按预算原因和节点记录跳过事件。"""
    trace.append(
        FromHarnessToTraceToolAppendBudgetReq(
            kind=kind,
            meta=meta,
            reason=reason,
            node=node,
        )
    )
