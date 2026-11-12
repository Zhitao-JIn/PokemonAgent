"""`merge_memory` 与 `read_child_memory` 的用法示范：父层吸收的两块地基。

**为什么这两个函数值得单独钉**：吸收路径的价值全在"不重不漏"上——
重复吸收要当场炸（静默跳过会让工作集看着对、账上多记一次），
排序口径要与记忆服务 `index()` 的行序一致（否则父层的工作集与"重新读一遍库"
的结果不同序，验收 I3 就无从谈起），补读只许碰一次库（多读一圈就退回"每圈全量"）。
"""

from __future__ import annotations

from typing import NamedTuple

import pytest

from pokemon_agent.harness.memory_reads import read_child_memory
from pokemon_agent.harness.working_set import merge_memory
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolIndexResp,
    FromHarnessToMemoryToolRecallItem,
)
from pokemon_agent.schemas.memory import MemoryIndexRow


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


# ---- read_child_memory ----


def _row(uuid: str, task_id: str) -> MemoryIndexRow:
    return MemoryIndexRow(
        id=uuid,
        kind="task",
        parent_id="e1",
        run_id="r1",
        episode_id="e1",
        task_id=task_id,
        index={"headline": "", "keys": [], "evidence": []},
        stamp={"termination": "goal_done", "steps_used": 1, "total_acts": 0},
        has_detail=True,
        created_order=0,
    )


def _item_for(uuid: str) -> FromHarnessToMemoryToolRecallItem:
    return FromHarnessToMemoryToolRecallItem(
        kind="task", uuid=uuid, payload={"task_id": "t1"}, content="summary"
    )


class _Memory:
    """只记调用的记忆口：`index` 交行，`expand` 交预先备好的返回。"""

    def __init__(
        self,
        rows: list[MemoryIndexRow],
        *,
        items: list[FromHarnessToMemoryToolRecallItem] | None = None,
        missing: list[str] | None = None,
    ) -> None:
        self._rows = rows
        self._items = items or []
        self._missing = missing or []
        self.index_requests: list[FromHarnessToMemoryToolIndexReq] = []
        self.expand_requests: list[FromHarnessToMemoryToolExpandReq] = []

    def index(self, req: FromHarnessToMemoryToolIndexReq) -> FromHarnessToMemoryToolIndexResp:
        self.index_requests.append(req)
        return FromHarnessToMemoryToolIndexResp(rows=self._rows)

    def expand(self, req: FromHarnessToMemoryToolExpandReq) -> FromHarnessToMemoryToolExpandResp:
        self.expand_requests.append(req)
        return FromHarnessToMemoryToolExpandResp(items=self._items, missing=self._missing)


def test_read_child_memory_returns_none_without_a_match() -> None:
    """0 行：返回 None，且**不发 expand**（没命中就没有要展开的东西）。"""
    memory = _Memory([_row("t-2", "t2")])

    hit = read_child_memory(
        memory,
        {"episode_id": "e1"},
        match=lambda row: row.run_id == "r1" and row.task_id == "t1",
    )

    assert hit is None
    assert len(memory.index_requests) == 1
    assert memory.index_requests[0].scope == {"episode_id": "e1"}
    assert memory.expand_requests == []


def test_read_child_memory_returns_the_single_match() -> None:
    """1 行：按 id 展开一次，交回完整记录。"""
    memory = _Memory([_row("t-1", "t1"), _row("t-2", "t2")], items=[_item_for("t-1")])

    hit = read_child_memory(
        memory,
        {"episode_id": "e1"},
        match=lambda row: row.run_id == "r1" and row.task_id == "t1",
    )

    assert hit is not None and hit.uuid == "t-1"
    assert [req.ids for req in memory.expand_requests] == [["t-1"]]


def test_read_child_memory_refuses_more_than_one_match() -> None:
    """多于 1 行：`match` 写错了，猜一条就是静默选错——当场炸。"""
    memory = _Memory([_row("t-1", "t1"), _row("t-3", "t1")])

    with pytest.raises(AssertionError, match="匹配到 2 条"):
        read_child_memory(
            memory,
            {"episode_id": "e1"},
            match=lambda row: row.run_id == "r1" and row.task_id == "t1",
        )

    assert memory.expand_requests == []


def test_read_child_memory_refuses_a_row_that_vanished_before_expand() -> None:
    """`index` 刚列出的行在 `expand` 里不见了 = 存储层违约，不当作"没有增量"。"""
    memory = _Memory([_row("t-1", "t1")], missing=["t-1"])

    with pytest.raises(AssertionError, match="missing"):
        read_child_memory(
            memory,
            {"episode_id": "e1"},
            match=lambda row: row.run_id == "r1" and row.task_id == "t1",
        )
