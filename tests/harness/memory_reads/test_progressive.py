"""合成目录树验证渐进读取循环的下钻、终止与账单。"""

from types import SimpleNamespace

import pytest

from pokemon_agent.brain import ExpansionChoice
from pokemon_agent.errors import BudgetExhausted, MaxRetriesExceeded
from pokemon_agent.harness.memory_reads import read_background
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSelectExpansionResp,
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolRecallItem,
)
from pokemon_agent.schemas.memory import MemoryIndexRow


def _row(identifier: str, kind: str, **scope: str) -> MemoryIndexRow:
    return MemoryIndexRow(
        id=identifier,
        kind=kind,
        parent_id="",
        index={"headline": identifier, "keys": [], "evidence": []},
        summary=f"summary {identifier}",
        stamp={
            "run": {"termination": "goal_done", "episodes": 1, "succeeded": 1},
            "episode": {"termination": "goal_done", "steps": 1, "acts_used": 1},
            "task": {"termination": "goal_done", "steps_used": 1, "total_acts": 1},
            "act": {"step": 1},
        }[kind],
        has_detail=True,
        created_order=len(identifier),
        **scope,
    )


class _Memory:
    def __init__(self) -> None:
        self.rows = {
            "root": [_row("r1", "run", run_id="r1"), _row("r2", "run", run_id="r2")],
            "r1": [_row("e1", "episode", run_id="r1", episode_id="e1")],
            "r2": [_row("e2", "episode", run_id="r2", episode_id="e2")],
            "e1": [_row("t1", "task", episode_id="e1", task_id="t1")],
            "e2": [_row("t2", "task", episode_id="e2", task_id="t2")],
        }
        self.expanded: list[list[str]] = []
        self.missing: set[str] = set()

    def index(self, req):
        scope = req.scope
        if "run_id" in scope:
            rows = self.rows.get(scope["run_id"], [])
        elif "episode_id" in scope:
            rows = self.rows.get(scope["episode_id"], [])
        else:
            rows = self.rows["root"]
        return SimpleNamespace(rows=rows)

    def expand(self, req):
        ids = list(req.ids)
        self.expanded.append(ids)
        items = [
            FromHarnessToMemoryToolRecallItem(kind="run", uuid=i, content=i, payload={})
            for i in ids
            if i not in self.missing
        ]
        return FromHarnessToMemoryToolExpandResp(
            items=items, missing=[i for i in ids if i in self.missing]
        )


class _Selector:
    def __init__(self, actions):
        self.actions = list(actions)
        self.requests = []

    def select_expansion(self, req):
        self.requests.append(req)
        action = self.actions.pop(0)
        if isinstance(action, Exception):
            raise action
        return FromHarnessToBrainToolSelectExpansionResp(
            choice=ExpansionChoice(expand=action, reason="scripted")
        )


class _Trace:
    def __init__(self) -> None:
        self.events = []

    def append(self, req):
        self.events.append(req)


def _read(memory, selector, *, rounds=4, trace=None):
    return read_background(
        memory,
        selector,
        {"campaign_id": "c"},
        keep=lambda _row: True,
        purpose="synthetic",
        max_rounds=rounds,
        max_ids=2,
        descend=True,
        trace=trace,
        trace_meta={"source": "test", "episode_id": "e", "step": 0},
    )


def test_progressive_descends_run_episode_then_task_in_catalog_order() -> None:
    memory, selector = _Memory(), _Selector([["r2", "r1"], ["e2", "e1"], ["t2", "t1"]])

    result = _read(memory, selector)

    assert [item.uuid for item in result] == ["r1", "e1", "t1", "r2", "e2", "t2"]
    assert memory.expanded == [["r2", "r1"], ["e2", "e1"], ["t2", "t1"]]


def test_progressive_stops_on_empty_choice_or_round_limit() -> None:
    memory, selector = _Memory(), _Selector([[]])
    assert _read(memory, selector) == []
    assert len(selector.requests) == 1

    memory, selector = _Memory(), _Selector([["r1"], ["e1"]])
    _read(memory, selector, rounds=1)
    assert len(selector.requests) == 1


def test_progressive_stops_after_two_selection_failures_without_raising() -> None:
    failure = MaxRetriesExceeded(2, "synthetic", source="select_expansion")
    memory, selector = _Memory(), _Selector([failure, failure, ["r1"]])

    assert _read(memory, selector) == []
    assert len(selector.requests) == 2


def test_progressive_stops_on_deadline_exhaustion_and_logs_audit() -> None:
    memory = _Memory()
    trace = _Trace()
    selector = _Selector([BudgetExhausted("select_expansion", reason="deadline")])

    assert _read(memory, selector, trace=trace) == []
    assert [event.kind for event in trace.events] == [
        "call_exhausted",
        "read_selection",
    ]


def test_progressive_missing_detail_is_logged_and_does_not_count_as_failure() -> None:
    memory, trace = _Memory(), _Trace()
    memory.missing.add("r1")
    selector = _Selector([["r1"], ["r2"]])

    result = _read(memory, selector, rounds=2, trace=trace)

    assert [item.uuid for item in result] == ["r2"]
    expansion = [event for event in trace.events if event.kind == "read_expansion"]
    assert expansion[0].missing_count == 1
    assert len(selector.requests) == 2


@pytest.mark.parametrize("ids", [["outside"], ["r1", "r1"], ["r1", "r2", "r3"]])
def test_progressive_invalid_ids_count_as_failures(ids: list[str]) -> None:
    memory, selector = _Memory(), _Selector([ids, ids])
    assert _read(memory, selector) == []
    assert len(selector.requests) == 2
