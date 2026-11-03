"""Exercise progressive memory reads with in-memory ports and scripted selections."""

from __future__ import annotations

import http.client
import json
import time
import urllib.request
from collections.abc import Iterator, Sequence

import httpx
import pytest

from pokemon_agent.brain import ExpansionChoice
from pokemon_agent.direct.trace import parse, render_request
from pokemon_agent.direct.trace.content import ReadExpansionContent, ReadSelectionContent
from pokemon_agent.errors import BudgetExhausted, MaxRetriesExceeded
from pokemon_agent.harness.memory_reads import build_situation, read_background
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSelectExpansionResp,
    FromHarnessToMemoryToolExpandResp,
    FromHarnessToMemoryToolIndexResp,
    FromHarnessToMemoryToolRecallItem,
    TraceEvent,
)
from pokemon_agent.schemas.memory import MemoryIndexRow
from pokemon_agent.world import FrameObservation, PlaceInWorld, RamReadout, TaskScene
from pokemon_agent.world.interface.domain.ram_readout import DecodedText, MenuVars, PartyMon

MODEL_REQUEST_ATTEMPTS: list[str] = []


@pytest.fixture(autouse=True)
def no_model_guard(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Block provider HTTP transports without importing or constructing providers."""
    attempt_start = len(MODEL_REQUEST_ATTEMPTS)

    def forbidden(*_args: object, **_kwargs: object) -> None:
        MODEL_REQUEST_ATTEMPTS.append("provider HTTP transport")
        raise AssertionError("model or network request attempted in progressive smoke test")

    monkeypatch.setattr(urllib.request, "urlopen", forbidden)
    monkeypatch.setattr(http.client.HTTPConnection, "request", forbidden)
    monkeypatch.setattr(httpx.Client, "request", forbidden)
    monkeypatch.setattr(httpx.AsyncClient, "request", forbidden)
    yield MODEL_REQUEST_ATTEMPTS
    assert len(MODEL_REQUEST_ATTEMPTS) == attempt_start


def _row(
    identifier: str,
    kind: str,
    *,
    parent_id: str = "",
    run_id: str = "",
    episode_id: str = "",
    task_id: str = "",
    created_order: int = 0,
) -> MemoryIndexRow:
    return MemoryIndexRow(
        id=identifier,
        kind=kind,
        parent_id=parent_id,
        run_id=run_id,
        episode_id=episode_id,
        task_id=task_id,
        goal=f"goal {identifier}",
        summary=f"summary {identifier}",
        index={"headline": f"headline {identifier}", "keys": [kind], "evidence": []},
        stamp={
            "run": {"termination": "goal_done", "episodes": 1, "succeeded": 1},
            "episode": {"termination": "goal_done", "steps": 1, "acts_used": 1},
            "task": {"termination": "goal_done", "steps_used": 1, "total_acts": 1},
            "act": {"step": 1},
        }[kind],
        has_detail=True,
        created_order=created_order,
    )


class MemoryTree:
    """Provide a run → episode → task tree, with act rows to verify filtering."""

    def __init__(self, missing: set[str] | None = None) -> None:
        r1 = _row("r1", "run", run_id="r1", created_order=1)
        r2 = _row("r2", "run", run_id="r2", created_order=2)
        r3 = _row("r3", "run", run_id="r3", created_order=3)
        e1 = _row("e1", "episode", parent_id="r1", run_id="r1", episode_id="e1")
        e2 = _row("e2", "episode", parent_id="r2", run_id="r2", episode_id="e2")
        t1 = _row("t1", "task", parent_id="e1", episode_id="e1", task_id="t1")
        act = _row("act1", "act", parent_id="t1", episode_id="e1", task_id="t1")
        self.scopes: dict[tuple[str, str], list[MemoryIndexRow]] = {
            ("campaign_id", "campaign"): [r1, r2, r3],
            ("run_id", "r1"): [e1],
            ("run_id", "r2"): [e2],
            ("run_id", "r3"): [],
            ("episode_id", "e1"): [t1, act],
            ("episode_id", "e2"): [],
        }
        self.records = {row.id: row for rows in self.scopes.values() for row in rows}
        self.records.update({row.id: row for row in (r1, r2, r3)})
        self.root_rows = [r1, r2, r3]
        self.missing = missing or set()
        self.expand_requests: list[list[str]] = []
        self.index_requests: list[dict[str, str]] = []

    def index(self, req: object) -> FromHarnessToMemoryToolIndexResp:
        scope = req.scope  # type: ignore[attr-defined]
        self.index_requests.append(dict(scope))
        if not scope:
            rows = self.root_rows
        else:
            key, value = next(iter(scope.items()))
            rows = self.scopes.get((key, value), [])
        return FromHarnessToMemoryToolIndexResp(rows=rows)

    def expand(self, req: object) -> FromHarnessToMemoryToolExpandResp:
        ids = list(req.ids)  # type: ignore[attr-defined]
        self.expand_requests.append(ids)
        items = [
            FromHarnessToMemoryToolRecallItem(
                kind=self.records[identifier].kind,
                uuid=identifier,
                content=f"detail {identifier}",
                payload={"id": identifier},
            )
            for identifier in ids
            if identifier not in self.missing
        ]
        return FromHarnessToMemoryToolExpandResp(
            items=items,
            missing=[identifier for identifier in ids if identifier in self.missing],
        )


class ScriptedSelector:
    def __init__(self, script: list[list[str] | Exception]) -> None:
        self.script = list(script)
        self.requests = []

    def select_expansion(self, req: object) -> FromHarnessToBrainToolSelectExpansionResp:
        self.requests.append(req)
        assert self.script, "selector was called beyond its scripted responses"
        result = self.script.pop(0)
        if isinstance(result, Exception):
            raise result
        return FromHarnessToBrainToolSelectExpansionResp(
            choice=ExpansionChoice(expand=result, reason="scripted choice")
        )


class MemoryTrace:
    """Render trace requests to typed events in memory for the production parser."""

    def __init__(self) -> None:
        self.requests = []
        self.events: list[TraceEvent] = []

    def append(self, req: object) -> None:
        self.requests.append(req)
        meta = {"run_id": "smoke-run", "branch": "main", **req.meta}  # type: ignore[attr-defined]
        for rendered in render_request(req):  # type: ignore[arg-type]
            now = time.time()
            self.events.append(
                TraceEvent(
                    uuid=f"memory-smoke-{len(self.events) + 1}",
                    seq=len(self.events) + 1,
                    kind=str(rendered.kind),
                    type=str(rendered.type),
                    started_at=rendered.started_at if rendered.started_at is not None else now,
                    ended_at=rendered.ended_at if rendered.ended_at is not None else now,
                    meta=json.dumps(meta),
                    content=json.dumps(rendered.content),
                )
            )


def _read(
    memory: MemoryTree,
    selector: ScriptedSelector,
    *,
    descend: bool = True,
    rounds: int = 4,
    max_ids: int = 2,
    trace: MemoryTrace | None = None,
) -> list[FromHarnessToMemoryToolRecallItem]:
    return read_background(
        memory,
        selector,
        {"campaign_id": "campaign"},
        keep=lambda _row: True,
        purpose="progressive-smoke",
        situation="goal: synthetic objective\nscene: walk",
        max_rounds=rounds,
        max_ids=max_ids,
        descend=descend,
        trace=trace,
        trace_meta={
            "source": "test_progressive_smoke_unit",
            "episode_id": "ep1",
            "task_id": "t1",
            "step": 7,
        },
    )


def test_progressive_smoke_descends_run_episode_task_in_catalog_order() -> None:
    memory = MemoryTree()
    selector = ScriptedSelector([["r1"], ["e1"], ["t1"], []])

    result = _read(memory, selector)

    assert [item.uuid for item in result] == ["r1", "e1", "t1"]
    assert len(selector.requests) == 4
    assert all(row.kind != "act" for req in selector.requests for row in req.catalog)
    assert memory.index_requests == [
        {"campaign_id": "campaign"},
        {"run_id": "r1"},
        {"episode_id": "e1"},
    ]


def test_progressive_smoke_writes_parseable_selection_and_expansion_ledgers() -> None:
    trace = MemoryTrace()
    _read(MemoryTree(), ScriptedSelector([["r1"], ["e1"], ["t1"], []]), trace=trace)

    parsed = [parse(event) for event in trace.events]
    selections = [item for item in parsed if item.kind == "read_selection"]
    expansions = [item for item in parsed if item.kind == "read_expansion"]
    assert len(parsed) == len(trace.events)
    assert len(selections) == 4
    assert len(expansions) == 3
    assert all(isinstance(item.content, ReadSelectionContent) for item in selections)
    assert all(isinstance(item.content, ReadExpansionContent) for item in expansions)
    assert all(
        item.meta.model_dump()
        == {
            "run_id": "smoke-run",
            "branch": "main",
            "source": "test_progressive_smoke_unit",
            "episode_id": "ep1",
            "task_id": "t1",
            "step": 7,
        }
        for item in parsed
    )
    assert all(
        set(item.content.model_dump())
        == {"purpose", "round", "catalog_count", "selected_ids", "reason", "source"}
        for item in selections
    )
    assert all(
        set(item.content.model_dump())
        == {"ids", "returned_count", "missing_count", "body_characters"}
        for item in expansions
    )


def test_progressive_smoke_stops_when_selection_is_empty() -> None:
    selector = ScriptedSelector([[]])

    assert _read(MemoryTree(), selector) == []
    assert len(selector.requests) == 1


def test_progressive_smoke_stops_when_max_rounds_is_reached() -> None:
    selector = ScriptedSelector([["r1"], ["e1"], ["t1"]])

    result = _read(MemoryTree(), selector, rounds=2)

    assert [item.uuid for item in result] == ["r1", "e1"]
    assert len(selector.requests) == 2
    assert selector.script == [["t1"]]


def test_progressive_smoke_stops_after_two_selector_failures() -> None:
    failures = [
        MaxRetriesExceeded(2, "scripted failure", source="select_expansion"),
        MaxRetriesExceeded(2, "scripted failure", source="select_expansion"),
        ["r1"],
    ]
    selector = ScriptedSelector(failures)

    assert _read(MemoryTree(), selector) == []
    assert len(selector.requests) == 2
    assert selector.script == [["r1"]]


def test_progressive_smoke_stops_on_deadline_exhaustion() -> None:
    trace = MemoryTrace()
    selector = ScriptedSelector([BudgetExhausted("select_expansion", reason="deadline")])

    assert _read(MemoryTree(), selector, trace=trace) == []
    assert len(selector.requests) == 1
    assert [item.kind for item in map(parse, trace.events)] == ["call_exhausted", "read_selection"]


def test_progressive_smoke_skips_missing_ids_without_blocking_next_selection() -> None:
    memory = MemoryTree(missing={"r1"})
    trace = MemoryTrace()
    selector = ScriptedSelector([["r1"], ["r2"]])

    result = _read(memory, selector, rounds=2, trace=trace)

    assert [item.uuid for item in result] == ["r2"]
    assert len(selector.requests) == 2
    parsed = [parse(event) for event in trace.events]
    expansions = [item.content for item in parsed if item.kind == "read_expansion"]
    assert [item.missing_count for item in expansions] == [1, 0]


@pytest.mark.parametrize(
    "invalid_ids",
    [["outside"], ["r1", "r1"], ["r1", "r2", "r3"]],
    ids=["outside-id", "duplicate-id", "over-max-ids"],
)
def test_progressive_smoke_retries_each_invalid_selection_once(invalid_ids: list[str]) -> None:
    selector = ScriptedSelector([invalid_ids, ["r1"], []])
    trace = MemoryTrace()

    result = _read(MemoryTree(), selector, trace=trace)

    assert [item.uuid for item in result] == ["r1"]
    assert len(selector.requests) == 3
    selections = [item for item in map(parse, trace.events) if item.kind == "read_selection"]
    assert len(selections) == 3
    assert selections[0].content.selected_ids == invalid_ids


def test_progressive_smoke_stops_after_two_invalid_selections() -> None:
    memory = MemoryTree()
    selector = ScriptedSelector([["outside"], ["outside"], ["r1"]])
    trace = MemoryTrace()

    assert _read(memory, selector, trace=trace) == []
    assert len(selector.requests) == 2
    assert selector.script == [["r1"]]
    assert memory.expand_requests == []


def test_fixed_smoke_matches_catalog_order_without_progressive_ledgers() -> None:
    memory = MemoryTree()
    trace = MemoryTrace()
    selector = ScriptedSelector([["r2", "r1"], []])

    result = _read(memory, selector, descend=False, trace=trace)

    assert [item.uuid for item in result] == ["r1", "r2"]
    assert memory.expand_requests == [["r2", "r1"]]
    assert not [
        event for event in trace.events if event.kind in {"read_selection", "read_expansion"}
    ]


@pytest.mark.parametrize("layer", ["run", "episode", "task"])
def test_situation_smoke_uses_whitelisted_observation_and_ram_fields(layer: str) -> None:
    observation = FrameObservation(
        step=2,
        place=PlaceInWorld(map_id=12, x=3, y=7),
        scene=TaskScene.WALK,
        facts={
            "scene": None,
            "dialog_text": "must not be copied",
            "options": ["must not be copied"],
            "facing": "north",
        },
    )
    ram = RamReadout(
        evaluation=None,
        in_battle=False,
        covered=True,
        text_source="decode",
        menu=MenuVars(current_item=1, max_item=3, top_x=0),
        money=125,
        bag=[],
        party=[PartyMon(species=25, level=8, hp=20, max_hp=24, status="ok")],
        decoded=DecodedText(dialog_text="private dialogue", options=["private option"], cursor="A"),
    )

    situation = build_situation(f"{layer} objective", observation, ram)

    assert situation == (
        f"goal: {layer} objective\nmap_id: 12\nscene: walk\n"
        "party: species_id=25, level=8, hp=20/24, status=ok\n"
        "money: 125\nin_battle: false"
    )
    assert all(
        value not in situation for value in ("x=3", "y=7", "dialog", "option", "has_recovery_item")
    )


def test_situation_smoke_omits_scene_when_observation_is_none() -> None:
    assert build_situation("objective", None) == "goal: objective"


def test_scripted_progressive_smoke_never_triggers_model_or_network_guards(
    no_model_guard: Sequence[str],
) -> None:
    assert no_model_guard == []
    assert MODEL_REQUEST_ATTEMPTS == []
