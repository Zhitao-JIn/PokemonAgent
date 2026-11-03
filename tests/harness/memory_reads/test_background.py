"""背景读取限制候选范围，展开后恢复目录顺序。"""

from types import SimpleNamespace

import pytest

from pokemon_agent.brain import ExpansionChoice
from pokemon_agent.harness.memory_reads import read_background, read_background_with_directory
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSelectExpansionResp,
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolRecallItem,
)
from pokemon_agent.schemas.memory import MemoryIndexRow


def _row(identifier: str) -> MemoryIndexRow:
    return MemoryIndexRow(
        id=identifier,
        kind="task",
        parent_id="ep",
        episode_id="ep",
        task_id=identifier,
        goal=identifier,
        index={"headline": "h", "keys": [], "evidence": []},
        summary="s",
        stamp={"termination": "stalled", "steps_used": 1, "total_acts": 1},
        child_count=0,
        has_detail=True,
        created_order=0,
    )


class _Memory:
    def __init__(self) -> None:
        self.expanded: list[list[str]] = []

    def index(self, _req):
        return SimpleNamespace(rows=[_row("a"), _row("b")])

    def expand(self, req):
        self.expanded.append(list(req.ids))
        return FromHarnessToMemoryToolExpandResp(
            items=[
                FromHarnessToMemoryToolRecallItem(
                    kind="task", uuid=identifier, content=identifier, payload={}
                )
                for identifier in req.ids
            ],
            missing=[],
        )


class _Selector:
    def __init__(self, choices: list[list[str]]) -> None:
        self.choices = choices
        self.requests = []

    def select_expansion(self, req):
        self.requests.append(req)
        return FromHarnessToBrainToolSelectExpansionResp(
            choice=ExpansionChoice(expand=self.choices.pop(0), reason="test")
        )


def test_background_returns_catalog_order_and_stops_after_one_round() -> None:
    memory, selector = _Memory(), _Selector([["b", "a"]])

    result = read_background(
        memory,
        selector,
        {"episode_id": "ep"},
        keep=lambda _row: True,
        purpose="task.background",
        max_rounds=1,
    )

    assert [item.uuid for item in result] == ["a", "b"]
    assert memory.expanded == [["b", "a"]]
    assert len(selector.requests) == 1


def test_background_directory_retains_summaries_for_unexpanded_candidates() -> None:
    memory, selector = _Memory(), _Selector([["b"]])

    items, directory = read_background_with_directory(
        memory,
        selector,
        {"episode_id": "ep"},
        keep=lambda _row: True,
        purpose="task.background",
        max_rounds=1,
    )

    assert [item.uuid for item in items] == ["b"]
    assert [row.id for row in directory] == ["a", "b"]
    assert [row.summary for row in directory] == ["s", "s"]


@pytest.mark.parametrize("choice", [["outside"], ["a", "a"]])
def test_background_rejects_invalid_or_duplicate_selection(choice: list[str]) -> None:
    memory, selector = _Memory(), _Selector([choice])

    with pytest.raises(AssertionError):
        read_background(
            memory,
            selector,
            {"episode_id": "ep"},
            keep=lambda _row: True,
            purpose="task.background",
            max_rounds=2,
        )


def test_background_rejects_an_already_expanded_id() -> None:
    memory, selector = _Memory(), _Selector([["a"], ["a"]])

    with pytest.raises(AssertionError, match="already expanded"):
        read_background(
            memory,
            selector,
            {"episode_id": "ep"},
            keep=lambda _row: True,
            purpose="task.background",
            max_rounds=2,
        )
