"""父层工作集的增量合并：**只追加、按键查重、可选稳定排序**。

吸收发生在父层 perceive 的 absorb 单元（episode 的 `absorb_task`、run 的
`absorb_episode`）：子层结算带来刚写进库的那一条，父层把它并进自己的
`working_set`——不再每圈对记忆服务做一次 `index + expand` 全量重读。

**为什么查重是断言、不是跳过**：同一份记忆被并进同一个工作集两次，说明
"每个已结算的 task / episode 恰好并入父层一次"这条不变量破了；静默跳过会让
工作集看起来是对的、账上却多记了一次吸收。

**排序口径与记忆服务的 `index()` 一致**（`memory/recall.py` 各 kind 的 `order`）：
ActMemory 按 `step`、TaskMemory 按 `total_acts`、EpisodeMemory 不排序（到达序 = 派发序）。
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Sequence
from typing import Any, TypeVar

M = TypeVar("M")


def merge_memory(
    current: Sequence[M],
    incoming: M,
    *,
    key: Callable[[M], Hashable],
    order: Callable[[M], Any] | None = None,
) -> list[M]:
    """把 `incoming` 追加到 `current` 的副本，返回新列表（入参一个都不改）。

    前置条件：`key(incoming)` 不在 `current` 里（重复吸收是调用方的 bug）；
    `order` 给定时，它对 `current` 的每一项与 `incoming` 都成立。
    后置条件：返回列表 = `current` 全部元素 + `incoming`，元素身份不变；
    给了 `order` 时按它**稳定**升序——并列项保持到达序（`current` 的原序在前，
    `incoming` 落在与它并列的末尾）。

    失败：重复键 → `AssertionError`（就地炸，不静默跳过）。
    """
    seen = {key(item) for item in current}
    incoming_key = key(incoming)
    assert incoming_key not in seen, f"同一条记忆被并进同一个工作集两次：{incoming_key!r}"
    merged = [*current, incoming]
    if order is not None:
        merged.sort(key=order)
    return merged


__all__ = ["merge_memory"]
