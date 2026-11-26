"""`task_done` 格（task 层）：**蒸 → 结**。

    summarize_task → close_task

素材是 perceive 装好的 `task_ctx.working_set`（本格不查库）。没有 ActMemory 时跳过
蒸（`reason` 留空、`memory` 为 None），结算照出。逐条正/负判断由 summarize_task 同一次调用完成。
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from ...compose import compose_units
from ..task_runtime import TaskRuntime
from ..task_state import TaskState
from .close_task import close_task
from .mechanical import mechanical_summary
from .summarize_task import summarize_task


def task_done(state: TaskState, runtime: Runtime[TaskRuntime]) -> dict[str, Any]:
    """按序跑收尾单元，返回全部增量的合并。"""
    summary = summarize_task if state.task_ctx.working_set else mechanical_summary
    updates = compose_units(state, runtime, (summary,))
    settled = state.model_copy(update=updates)
    updates.update(close_task(settled, runtime))
    return updates


__all__ = ["task_done"]
