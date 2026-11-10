"""先兄弟读口保留完整根目录，并只展开被选择的节点。"""

from types import SimpleNamespace

import pytest

from pokemon_agent.brain import ExpansionChoice
from pokemon_agent.harness.memory_reads import read_prior_siblings
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSelectExpansionResp,
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolRecallItem,
)
from pokemon_agent.schemas.memory import MemoryIndexRow, TaskMemory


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


def _payload(identifier: str) -> dict:
    return TaskMemory(
        run_id="r",
        episode_id="ep",
        task_id=identifier,
        goal=identifier,
        termination="stalled",
        steps_used=1,
        total_acts=1,
        summary=f"summary {identifier}",
        quality_score=0.5,
        quality_rationale="q",
        facts=[],
        pointers=[],
        index={"headline": "h", "keys": [], "evidence": []},
        task_goal_id="",
        reason="",
        summary_source="llm",
    ).model_dump(mode="json")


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
                    kind="task", uuid=identifier, content=identifier, payload=_payload(identifier)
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


def _read(memory: _Memory, selector: _Selector, *, rounds: int = 1, expanded: int = 2):
    return read_prior_siblings(
        memory,
        selector,
        {"episode_id": "ep"},
        keep=lambda _row: True,
        purpose="task.background",
        max_rounds=rounds,
        max_expanded=expanded,
    )


def test_tree_preserves_catalog_order_and_stops_after_one_round() -> None:
    memory, selector = _Memory(), _Selector([["b", "a"]])

    result = _read(memory, selector)

    assert [node.row.id for node in result] == ["a", "b"]
    assert [node.body.task_id for node in result if node.body is not None] == ["a", "b"]
    assert memory.expanded == [["b", "a"]]
    assert len(selector.requests) == 1


def test_tree_retains_folded_candidate_and_its_summary() -> None:
    memory, selector = _Memory(), _Selector([["b"]])

    result = _read(memory, selector)

    assert [node.row.id for node in result] == ["a", "b"]
    assert [node.row.summary for node in result] == ["s", "s"]
    assert result[0].body is None and result[0].children == []
    assert result[1].body is not None


@pytest.mark.parametrize("choice", [["outside"], ["a", "a"], ["a", "b", "outside"]])
def test_invalid_or_duplicate_selection_twice_leaves_roots_folded(choice: list[str]) -> None:
    memory, selector = _Memory(), _Selector([choice, choice])

    result = _read(memory, selector, rounds=2)

    assert [node.row.id for node in result] == ["a", "b"]
    assert all(node.body is None for node in result)
    assert memory.expanded == []
    assert len(selector.requests) == 2


def test_already_expanded_id_counts_as_a_selection_failure() -> None:
    memory, selector = _Memory(), _Selector([["a"], ["a"], ["a"]])

    result = _read(memory, selector, rounds=3)

    assert result[0].body is not None and result[1].body is None
    assert memory.expanded == [["a"]]
    assert len(selector.requests) == 3


def test_empty_roots_never_call_selector() -> None:
    memory = _Memory()
    memory.index = lambda _req: SimpleNamespace(rows=[])
    selector = _Selector([])

    assert _read(memory, selector) == []
    assert selector.requests == []
