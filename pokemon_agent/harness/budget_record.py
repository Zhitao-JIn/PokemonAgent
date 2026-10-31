"""预算收紧与跳过的记账；不调用模型或人审。"""

from __future__ import annotations

import json
from typing import Any

from pokemon_agent.direct.interface import TraceToolPort
from pokemon_agent.schemas.harness import FromHarnessToTraceToolAppendReq, TraceKind


def budget_meta(state: Any, layer: str, source: str) -> dict[str, object]:  # noqa: ANN401
    """按三层账面位置返回四个调用方标签。"""
    return {
        "source": f"{layer}.{source}",
        "episode_id": state.run_id if layer == "run" else state.episode_id,
        "task_id": state.run_id if layer == "run" else state.task_id if layer == "task" else "",
        "step": state.step + 1,
    }


def record_budget(
    trace: TraceToolPort,
    meta: dict[str, object],
    kind: TraceKind,
    **content: object,  # noqa: ANN401
) -> None:
    """预算策略变化显式记账；使用既有 text 信封字段。"""
    trace.append(
        FromHarnessToTraceToolAppendReq(
            kind=kind,
            meta=meta,
            text=json.dumps(content, ensure_ascii=False),
        )
    )
