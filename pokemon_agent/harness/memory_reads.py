"""Shared working-set and fixed or progressive background memory reads."""

import time
from collections.abc import Callable, Sequence

from pokemon_agent.brain import CatalogEntry
from pokemon_agent.direct.interface import MemoryToolPort, SelectExpansionPort, TraceToolPort
from pokemon_agent.errors import BudgetExhausted, MaxRetriesExceeded
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSelectExpansionReq,
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolRecallItem,
    FromHarnessToTraceToolAppendReq,
    TraceKind,
)
from pokemon_agent.schemas.memory import MemoryIndexRow
from pokemon_agent.world import FrameObservation, RamReadout


def read_working_set(
    memory: MemoryToolPort, scope: dict[str, str]
) -> list[FromHarnessToMemoryToolRecallItem]:
    rows = memory.index(FromHarnessToMemoryToolIndexReq(scope=scope)).rows
    ids = [row.id for row in rows]
    response = memory.expand(FromHarnessToMemoryToolExpandReq(ids=ids))
    assert not response.missing, f"memory index rows missing during expand: {response.missing}"
    by_id = {item.uuid: item for item in response.items}
    assert set(by_id) == set(ids), "memory expand returned an unexpected working set"
    return [by_id[uuid] for uuid in ids]


def read_background(
    memory: MemoryToolPort,
    selector: SelectExpansionPort,
    scope: dict[str, str],
    *,
    keep: Callable[[MemoryIndexRow], bool],
    purpose: str,
    situation: str = "",
    max_rounds: int = 2,
    max_ids: int = 2,
    descend: bool = False,
    trace: TraceToolPort | None = None,
    trace_meta: dict[str, str | int] | None = None,
) -> list[FromHarnessToMemoryToolRecallItem]:
    items, _directory = read_background_with_directory(
        memory,
        selector,
        scope,
        keep=keep,
        purpose=purpose,
        situation=situation,
        max_rounds=max_rounds,
        max_ids=max_ids,
        descend=descend,
        trace=trace,
        trace_meta=trace_meta,
    )
    return items


def read_background_with_directory(
    memory: MemoryToolPort,
    selector: SelectExpansionPort,
    scope: dict[str, str],
    *,
    keep: Callable[[MemoryIndexRow], bool],
    purpose: str,
    situation: str = "",
    max_rounds: int = 2,
    max_ids: int = 2,
    descend: bool = False,
    trace: TraceToolPort | None = None,
    trace_meta: dict[str, str | int] | None = None,
) -> tuple[list[FromHarnessToMemoryToolRecallItem], list[MemoryIndexRow]]:
    """Read selected background records and return the full filtered directory."""
    assert purpose
    assert max_rounds >= 0
    assert max_ids > 0
    rows = memory.index(FromHarnessToMemoryToolIndexReq(scope=scope)).rows
    selected_rows = [row for row in rows if keep(row)]
    if not descend:
        catalog = [_catalog_entry(row) for row in selected_rows]
        allowed = {entry.id for entry in catalog}
        expanded: set[str] = set()
        items: dict[str, FromHarnessToMemoryToolRecallItem] = {}
        for used_rounds in range(max_rounds):
            choice = selector.select_expansion(
                FromHarnessToBrainToolSelectExpansionReq(
                    purpose=purpose,
                    situation=situation,
                    catalog=catalog,
                    expanded=list(expanded),
                    rounds_left=max_rounds - used_rounds,
                    max_ids=max_ids,
                )
            ).choice
            ids = choice.expand
            assert len(ids) == len(set(ids)), "selector returned duplicate ids"
            assert set(ids) <= allowed, "selector returned id outside catalog"
            assert not set(ids) & expanded, "selector returned an already expanded id"
            if not ids:
                break
            response = memory.expand(FromHarnessToMemoryToolExpandReq(ids=ids))
            assert not response.missing, (
                f"memory index rows missing during expand: {response.missing}"
            )
            assert {item.uuid for item in response.items} == set(ids), (
                "memory expand result mismatch"
            )
            items.update({item.uuid: item for item in response.items})
            expanded.update(ids)
        return [items[row.id] for row in selected_rows if row.id in items], selected_rows

    return (
        _read_progressive_background(
            memory,
            selector,
            selected_rows,
            purpose=purpose,
            situation=situation,
            max_rounds=max_rounds,
            max_ids=max_ids,
            trace=trace,
            trace_meta=trace_meta,
        ),
        selected_rows,
    )


def build_situation(
    goal_text: str,
    observation: FrameObservation | None,
    ram: RamReadout | None = None,
) -> str:
    """Render available goal, observation, and RAM fields; omit frames and route data."""
    parts: list[str] = []
    if goal_text:
        parts.append(f"goal: {goal_text}")
    if observation is not None:
        if observation.place is not None:
            parts.append(f"map_id: {observation.place.map_id}")
        parts.append(f"scene: {observation.scene.value}")
    if ram is not None:
        party = "; ".join(
            f"species_id={mon.species}, level={mon.level}, hp={mon.hp}/{mon.max_hp}, "
            f"status={mon.status}"
            for mon in ram.party
        )
        if party:
            parts.append(f"party: {party}")
        parts.append(f"money: {ram.money}")
        parts.append(f"in_battle: {str(ram.in_battle).lower()}")
    return "\n".join(parts)


def _read_progressive_background(
    memory: MemoryToolPort,
    selector: SelectExpansionPort,
    roots: list[MemoryIndexRow],
    *,
    purpose: str,
    situation: str,
    max_rounds: int,
    max_ids: int,
    trace: TraceToolPort | None,
    trace_meta: dict[str, str | int] | None,
) -> list[FromHarnessToMemoryToolRecallItem]:
    children: dict[str, list[MemoryIndexRow]] = {}
    expanded: set[str] = set()
    items: dict[str, FromHarnessToMemoryToolRecallItem] = {}
    failures = 0
    for round_number in range(1, max_rounds + 1):
        directory = _flatten_rows(roots, children)
        available = [row for row in directory if row.has_detail and row.id not in expanded]
        if not available:
            break
        catalog = [_catalog_entry(row) for row in available]
        started_at = time.time()
        try:
            response = selector.select_expansion(
                FromHarnessToBrainToolSelectExpansionReq(
                    purpose=purpose,
                    situation=situation,
                    catalog=catalog,
                    expanded=list(expanded),
                    rounds_left=max_rounds - round_number + 1,
                    max_ids=max_ids,
                )
            )
        except MaxRetriesExceeded as exc:
            _record_selection_calls(trace, trace_meta, exc.calls)
            _record_call_exhausted(trace, trace_meta)
            _record_selection(
                trace,
                trace_meta,
                purpose=purpose,
                round_number=round_number,
                catalog_count=len(available),
                selected_ids=[],
                reason=f"selection failed: {exc.last_reason}",
                started_at=started_at,
            )
            failures += 1
            if failures >= 2:
                break
            continue
        except BudgetExhausted as exc:
            _record_selection_calls(trace, trace_meta, exc.calls)
            _record_call_exhausted(trace, trace_meta)
            _record_selection(
                trace,
                trace_meta,
                purpose=purpose,
                round_number=round_number,
                catalog_count=len(available),
                selected_ids=[],
                reason=f"selection budget exhausted: {exc.reason}",
                started_at=started_at,
            )
            break

        choice = response.choice
        ids = choice.expand
        if response.calls:
            _record_selection_calls(trace, trace_meta, response.calls)
        _record_selection(
            trace,
            trace_meta,
            purpose=purpose,
            round_number=round_number,
            catalog_count=len(available),
            selected_ids=ids,
            reason=choice.reason,
            started_at=started_at,
        )
        valid_ids = {row.id for row in available}
        if (
            len(ids) > max_ids
            or len(ids) != len(set(ids))
            or not set(ids) <= valid_ids
            or set(ids) & expanded
        ):
            failures += 1
            if failures >= 2:
                break
            continue
        if not ids:
            break

        by_id = {row.id: row for row in available}
        memory_response = memory.expand(FromHarnessToMemoryToolExpandReq(ids=ids))
        returned = {item.uuid: item for item in memory_response.items}
        expanded.update(ids)
        items.update(returned)
        _record_expansion(
            trace,
            trace_meta,
            ids=ids,
            returned_count=len(returned),
            missing_count=len(memory_response.missing),
            body_characters=sum(len(item.content) for item in returned.values()),
        )
        children.update(
            {
                row.id: _child_rows(memory, row)
                for record_id, row in by_id.items()
                if record_id in returned
            }
        )
    ordered = _flatten_rows(roots, children)
    return [items[row.id] for row in ordered if row.id in items]


def _catalog_entry(row: MemoryIndexRow) -> CatalogEntry:
    return CatalogEntry(
        id=row.id,
        kind=row.kind,
        goal=row.goal,
        headline=row.index.headline,
        keys=list(row.index.keys),
        summary=row.summary,
    )


def _child_rows(memory: MemoryToolPort, row: MemoryIndexRow) -> list[MemoryIndexRow]:
    if row.kind == "run" and row.run_id:
        scope = {"run_id": row.run_id}
    elif row.kind == "episode" and row.episode_id:
        scope = {"episode_id": row.episode_id}
    else:
        return []
    return [
        child
        for child in memory.index(FromHarnessToMemoryToolIndexReq(scope=scope)).rows
        if child.kind != "act"
    ]


def _flatten_rows(
    roots: Sequence[MemoryIndexRow], children: dict[str, list[MemoryIndexRow]]
) -> list[MemoryIndexRow]:
    ordered: list[MemoryIndexRow] = []
    seen: set[str] = set()

    def visit(row: MemoryIndexRow) -> None:
        if row.id in seen:
            return
        seen.add(row.id)
        ordered.append(row)
        for child in children.get(row.id, []):
            visit(child)

    for root in roots:
        if root.kind != "act":
            visit(root)
    return ordered


def _record_selection_calls(
    trace: TraceToolPort | None,
    trace_meta: dict[str, str | int] | None,
    calls: Sequence[object],
) -> None:
    if trace is None or not calls:
        return
    trace.append(
        FromHarnessToTraceToolAppendReq(
            kind=TraceKind.SELECT_EXPANSION_CALL,
            meta=_meta(trace_meta),
            calls=list(calls),
        )
    )


def _record_call_exhausted(
    trace: TraceToolPort | None, trace_meta: dict[str, str | int] | None
) -> None:
    if trace is not None:
        trace.append(
            FromHarnessToTraceToolAppendReq(
                kind=TraceKind.CALL_EXHAUSTED,
                meta=_meta(trace_meta),
                link="select_expansion",
            )
        )


def _record_selection(
    trace: TraceToolPort | None,
    trace_meta: dict[str, str | int] | None,
    *,
    purpose: str,
    round_number: int,
    catalog_count: int,
    selected_ids: list[str],
    reason: str,
    started_at: float,
) -> None:
    if trace is not None:
        trace.append(
            FromHarnessToTraceToolAppendReq(
                kind=TraceKind.READ_SELECTION,
                meta=_meta(trace_meta),
                purpose=purpose,
                selection_round=round_number,
                catalog_count=catalog_count,
                selected_ids=selected_ids,
                selection_reason=reason,
                selection_source="progressive",
                started_at=started_at,
                ended_at=time.time(),
            )
        )


def _record_expansion(
    trace: TraceToolPort | None,
    trace_meta: dict[str, str | int] | None,
    *,
    ids: list[str],
    returned_count: int,
    missing_count: int,
    body_characters: int,
) -> None:
    if trace is not None:
        trace.append(
            FromHarnessToTraceToolAppendReq(
                kind=TraceKind.READ_EXPANSION,
                meta=_meta(trace_meta),
                expanded_ids=ids,
                returned_count=returned_count,
                missing_count=missing_count,
                body_characters=body_characters,
            )
        )


def _meta(meta: dict[str, str | int] | None) -> dict[str, str | int]:
    return meta or {
        "source": "memory_reads.read_background",
        "episode_id": "",
        "task_id": "",
        "step": 0,
    }


__all__ = [
    "build_situation",
    "read_background",
    "read_background_with_directory",
    "read_working_set",
]
