"""合成目录树验证先兄弟读取的可见性、累计额度、终止与账单。"""

from types import SimpleNamespace

import pytest

from pokemon_agent.brain import ExpansionChoice
from pokemon_agent.errors import BudgetExhausted, MaxRetriesExceeded
from pokemon_agent.harness.memory_reads import read_prior_siblings
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSelectExpansionResp,
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolRecallItem,
)
from pokemon_agent.schemas.memory import EpisodeMemory, MemoryIndexRow, RunMemory, TaskMemory


def _row(identifier: str, kind: str, **scope: str) -> MemoryIndexRow:
    parent_id = scope.pop("parent_id", "")
    return MemoryIndexRow(
        id=identifier,
        kind=kind,
        parent_id=parent_id,
        index={"headline": identifier, "keys": [], "evidence": []},
        summary=f"summary {identifier}",
        stamp={
            "run": {"termination": "goal_done", "episodes": 1, "succeeded": 1},
            "episode": {"termination": "goal_done", "steps": 1, "acts_used": 1},
            "task": {"termination": "goal_done", "steps_used": 1, "total_acts": 1},
        }[kind],
        has_detail=True,
        created_order=len(identifier),
        **scope,
    )


def _payload(identifier: str, kind: str) -> dict:
    common = {
        "termination": "goal_done",
        "summary": f"summary {identifier}",
        "quality_score": 0.5,
        "quality_rationale": "q",
        "pointers": [],
        "index": {"headline": identifier, "keys": [], "evidence": []},
    }
    if kind == "run":
        return RunMemory(
            run_id=identifier,
            campaign_id="default",
            run_goal=identifier,
            episodes=1,
            succeeded=1,
            acts_used=0,
            reason="",
            summary_source="llm",
            **common,
        ).model_dump(mode="json")
    if kind == "episode":
        return EpisodeMemory(
            episode_id=identifier,
            run_id="r1",
            run_goal="",
            episode_goal_id=identifier,
            goal=identifier,
            steps=1,
            acts_used=0,
            reason="",
            summary_source="llm",
            **common,
        ).model_dump(mode="json")
    return TaskMemory(
        run_id="r1",
        episode_id="e1",
        task_id=identifier,
        task_goal_id=identifier,
        goal=identifier,
        steps_used=1,
        total_acts=1,
        reason="",
        summary_source="llm",
        facts=[],
        **common,
    ).model_dump(mode="json")


class _Memory:
    def __init__(self) -> None:
        self.rows = {
            "root": [_row("r1", "run", run_id="r1"), _row("r2", "run", run_id="r2")],
            "r1": [_row("e1", "episode", parent_id="r1", run_id="r1", episode_id="e1")],
            "r2": [_row("e2", "episode", parent_id="r2", run_id="r2", episode_id="e2")],
            "e1": [_row("t1", "task", parent_id="e1", run_id="r1", episode_id="e1", task_id="t1")],
            "e2": [_row("t2", "task", parent_id="e2", run_id="r2", episode_id="e2", task_id="t2")],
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
        by_id = {row.id: row for rows in self.rows.values() for row in rows}
        items = [
            FromHarnessToMemoryToolRecallItem(
                kind=by_id[i].kind, uuid=i, content=i, payload=_payload(i, by_id[i].kind)
            )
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


def _read(memory, selector, *, rounds=4, expanded=6, trace=None):
    return read_prior_siblings(
        memory,
        selector,
        {"campaign_id": "c"},
        keep=lambda _row: True,
        purpose="synthetic",
        max_rounds=rounds,
        max_expanded=expanded,
        trace=trace,
        trace_meta={"source": "test", "episode_id": "e", "task_id": "", "step": 0},
    )


def test_progressive_descends_only_through_expanded_parents() -> None:
    memory, selector = _Memory(), _Selector([["r2", "r1"], ["e2", "e1"], ["t2", "t1"]])

    result = _read(memory, selector)

    assert [node.row.id for node in result] == ["r1", "r2"]
    assert [node.row.id for node in result[0].children] == ["e1"]
    assert result[0].children[0].children[0].row.id == "t1"
    assert result[1].children[0].children[0].row.id == "t2"
    assert [[entry.id for entry in req.catalog] for req in selector.requests] == [
        ["r1", "r2"],
        ["e1", "e2"],
        ["t1", "t2"],
    ]
    assert result[0].children[0].row.parent_id == result[0].row.id
    assert result[0].children[0].children[0].row.parent_id == result[0].children[0].row.id
    assert memory.expanded == [["r2", "r1"], ["e2", "e1"], ["t2", "t1"]]


def test_progressive_stops_on_empty_choice_or_round_limit() -> None:
    memory, selector = _Memory(), _Selector([[]])
    result = _read(memory, selector)
    assert [node.row.id for node in result] == ["r1", "r2"]
    assert all(node.body is None for node in result)
    assert len(selector.requests) == 1

    memory, selector = _Memory(), _Selector([["r1"], ["e1"]])
    result = _read(memory, selector, rounds=1)
    assert result[0].body is not None and result[0].children[0].body is None
    assert len(selector.requests) == 1


@pytest.mark.parametrize(("rounds", "expanded"), [(0, 2), (2, 0)])
def test_zero_limits_return_all_folded_roots_without_selector(rounds: int, expanded: int) -> None:
    selector = _Selector([])
    result = _read(_Memory(), selector, rounds=rounds, expanded=expanded)
    assert [node.row.id for node in result] == ["r1", "r2"]
    assert all(node.body is None and node.children == [] for node in result)
    assert selector.requests == []


def test_max_expanded_is_a_total_budget_across_rounds() -> None:
    memory, selector = _Memory(), _Selector([["r1", "r2"], ["e1"]])
    result = _read(memory, selector, expanded=2)
    assert all(node.body is not None for node in result)
    assert all(node.children[0].body is None for node in result)
    assert len(selector.requests) == 1
    assert selector.requests[0].max_ids == 2


def test_progressive_stops_after_two_selection_failures_without_raising() -> None:
    failure = MaxRetriesExceeded(2, "synthetic", source="select_expansion")
    memory, selector = _Memory(), _Selector([failure, failure, ["r1"]])

    result = _read(memory, selector)
    assert all(node.body is None for node in result)
    assert len(selector.requests) == 2


def test_progressive_stops_on_deadline_exhaustion_and_logs_audit() -> None:
    memory = _Memory()
    trace = _Trace()
    selector = _Selector([BudgetExhausted("select_expansion", reason="deadline")])

    result = _read(memory, selector, trace=trace)
    assert all(node.body is None for node in result)
    assert [event.kind for event in trace.events] == ["call_exhausted", "read_selection"]


def test_progressive_missing_detail_is_logged_and_does_not_count_as_failure() -> None:
    memory, trace = _Memory(), _Trace()
    memory.missing.add("r1")
    selector = _Selector([["r1"], ["r2"]])

    result = _read(memory, selector, rounds=2, trace=trace)

    assert result[0].body is None and result[1].body is not None
    expansion = [event for event in trace.events if event.kind == "read_expansion"]
    assert expansion[0].missing_count == 1
    assert len(selector.requests) == 2


@pytest.mark.parametrize("ids", [["outside"], ["r1", "r1"], ["r1", "r2", "r3"]])
def test_progressive_invalid_ids_count_as_failures(ids: list[str]) -> None:
    memory, selector = _Memory(), _Selector([ids, ids])
    result = _read(memory, selector, expanded=2)
    assert all(node.body is None for node in result)
    assert len(selector.requests) == 2
