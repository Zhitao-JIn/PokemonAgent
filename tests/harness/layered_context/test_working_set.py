"""`merge_memory` 的用法示范：父层吸收的地基。

**为什么这个函数值得单独钉**：吸收路径的价值全在"不重不漏"上——
重复吸收要当场炸（静默跳过会让工作集看着对、账上多记一次），
排序口径要与写入时的步序一致（否则父层的工作集与"重新读一遍库"
的结果不同序，验收 I3 就无从谈起）。
"""

from __future__ import annotations

from typing import NamedTuple

import pytest

from pokemon_agent.harness.working_set import merge_memory


class _Item(NamedTuple):
    """最小可排序记忆：身份一列、排序键一列。"""

    id: str
    step: int


def _item(item_id: str, step: int) -> _Item:
    return _Item(item_id, step)


# ---- merge_memory ----


def test_merge_appends_and_sorts_by_the_requested_order() -> None:
    """给了 `order` 就按它升序——与记忆服务 `index()` 的行序对齐。"""
    current = [_item("a", 3)]

    merged = merge_memory(current, _item("b", 1), key=lambda i: i.id, order=lambda i: i.step)

    assert [i.id for i in merged] == ["b", "a"]


def test_ties_keep_arrival_order() -> None:
    """并列时保持到达序：`current` 的原序在前，`incoming` 落在并列的末尾。"""
    current = [_item("a", 2), _item("b", 2)]

    merged = merge_memory(current, _item("c", 2), key=lambda i: i.id, order=lambda i: i.step)

    assert [i.id for i in merged] == ["a", "b", "c"]


def test_a_duplicate_key_is_refused() -> None:
    """同一份记忆并两次 = 不变量破了，不许静默跳过。"""
    current = [_item("a", 1)]

    with pytest.raises(AssertionError, match="两次"):
        merge_memory(current, _item("a", 2), key=lambda i: i.id)


def test_inputs_are_not_mutated() -> None:
    """入参一个都不改：返回的是新列表。"""
    current = [_item("a", 3), _item("b", 1)]
    incoming = _item("c", 2)

    merged = merge_memory(current, incoming, key=lambda i: i.id, order=lambda i: i.step)

    assert [i.id for i in current] == ["a", "b"]
    assert incoming == _item("c", 2)
    assert merged is not current
    assert [i.id for i in merged] == ["b", "c", "a"]


