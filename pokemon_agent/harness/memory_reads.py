"""Shared working-set and selected-background memory reads."""

from collections.abc import Callable

from pokemon_agent.brain import CatalogEntry
from pokemon_agent.direct.interface import MemoryToolPort, SelectExpansionPort
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSelectExpansionReq,
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolRecallItem,
)
from pokemon_agent.schemas.memory import MemoryIndexRow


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
) -> list[FromHarnessToMemoryToolRecallItem]:
    assert purpose
    assert max_rounds >= 0
    rows = memory.index(FromHarnessToMemoryToolIndexReq(scope=scope)).rows
    selected_rows = [row for row in rows if keep(row)]
    catalog = [
        CatalogEntry(
            id=row.id,
            kind=row.kind,
            goal=row.goal,
            headline=row.index.headline,
            keys=list(row.index.keys),
            summary=row.summary,
        )
        for row in selected_rows
    ]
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
            )
        ).choice
        ids = choice.expand
        assert len(ids) == len(set(ids)), "selector returned duplicate ids"
        assert set(ids) <= allowed, "selector returned id outside catalog"
        assert not set(ids) & expanded, "selector returned an already expanded id"
        if not ids:
            break
        response = memory.expand(FromHarnessToMemoryToolExpandReq(ids=ids))
        assert not response.missing, f"memory index rows missing during expand: {response.missing}"
        assert {item.uuid for item in response.items} == set(ids), "memory expand result mismatch"
        items.update({item.uuid: item for item in response.items})
        expanded.update(ids)
    return [items[row.id] for row in selected_rows if row.id in items]
