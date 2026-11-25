"""Shared working-set reads, single-row catch-up reads, and progressively expanded sibling trees."""

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import ValidationError

from pokemon_agent.brain import CatalogEntry
from pokemon_agent.direct.interface import (
    MemlabToolPort,
    MemoryToolPort,
    SelectExpansionPort,
    TraceToolPort,
)
from pokemon_agent.errors import BudgetExhausted, MaxRetriesExceeded
from pokemon_agent.mcpclient import McpToolError, McpTransportError
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolSelectExpansionReq,
    FromHarnessToMemoryToolExpandReq,
    FromHarnessToMemoryToolIndexReq,
    FromHarnessToMemoryToolRecallItem,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToMemlabToolRetrieveReq,
    FromHarnessToMemlabToolRetrieveResp,
    FromHarnessToTraceToolAppendCallExhaustedReq,
    FromHarnessToTraceToolAppendCallReq,
    FromHarnessToTraceToolAppendReadExpansionReq,
    FromHarnessToTraceToolAppendReadSelectionReq,
    RetrievedNote,
    TraceMeta,
)
from pokemon_agent.schemas.memory import (
    EpisodeMemory,
    MemoryIndexRow,
    MemoryTreeNode,
    RunMemory,
    TaskMemory,
)
from pokemon_agent.world import FrameObservation, RamReadout


def read_working_set(
    memory: MemoryToolPort, scope: dict[str, str], *, run_id: str
) -> list[FromHarnessToMemoryToolRecallItem]:
    """Read and expand rows from one scope, limited to the requested run.

    Caller guarantees a non-empty ``run_id``.
    """
    assert run_id, "read_working_set() needs a non-empty run_id"
    rows = [
        row
        for row in memory.index(FromHarnessToMemoryToolIndexReq(scope=scope)).rows
        if row.run_id == run_id
    ]
    ids = [row.id for row in rows]
    response = memory.expand(FromHarnessToMemoryToolExpandReq(ids=ids))
    assert not response.missing, f"memory index rows missing during expand: {response.missing}"
    by_id = {item.uuid: item for item in response.items}
    assert set(by_id) == set(ids), "memory expand returned an unexpected working set"
    return [by_id[uuid] for uuid in ids]


def read_child_memory(
    memory: MemoryToolPort,
    scope: dict[str, str],
    *,
    match: Callable[[MemoryIndexRow], bool],
) -> FromHarnessToMemoryToolRecallItem | None:
    """按作用域补读**一条**子层记忆（父层吸收的 `store_catchup` 路径）。

    子层结算没带记忆时（异常收场、空章、`memorize` 报 `existing`），父层不能
    静默丢掉这一次经历——按 id 从库里读回来，补齐同一份增量。

    **只做一次 `index` + 至多一次 `expand`**：`index(scope)` 列出该作用域的直接子层，
    `match` 过滤后必须**至多一行**；无匹配返回 None，多于一行直接断言
    （同一 scope 下两条候选 = 调用方的 `match` 写错了，猜一条就是静默选错）。

    前置条件：`scope` 恰好一个受支持的层级键（`index` 自己断言）。
    后置条件：返回值是 `expand` 出来的完整记录；`index` 刚列出的 id 在
    `expand` 里必须还在（`missing` 非空 = 存储层违约）。
    """
    listing = memory.index(FromHarnessToMemoryToolIndexReq(scope=scope))
    rows = [row for row in listing.rows if match(row)]
    assert len(rows) <= 1, (
        f"scope {scope} 下匹配到 {len(rows)} 条子层记忆：{[row.id for row in rows]}——"
        "`match` 应当只认一条"
    )
    if not rows:
        return None
    target = rows[0]
    response = memory.expand(FromHarnessToMemoryToolExpandReq(ids=[target.id]))
    assert not response.missing, f"memory index row missing during expand: {response.missing}"
    (item,) = response.items
    assert item.uuid == target.id, f"expand 换回了一条别的记忆：{item.uuid!r} != {target.id!r}"
    return item


def read_prior_siblings(
    memory: MemoryToolPort,
    selector: SelectExpansionPort,
    scope: dict[str, str],
    *,
    keep: Callable[[MemoryIndexRow], bool],
    purpose: str,
    situation: str = "",
    max_rounds: int,
    max_expanded: int,
    trace: TraceToolPort | None = None,
    trace_meta: dict[str, str | int] | None = None,
) -> list[MemoryTreeNode]:
    """Return all kept roots while expanding at most ``max_expanded`` visible nodes.

    Only roots and children of expanded nodes enter the selector catalog. Expanded
    bodies omit representative frames. The memory service labels a direct child
    row with its parent's business id (``run_id`` / ``episode_id``), whereas the
    tree schema proves parentage with the parent's internal ``row.id``; assembly
    therefore rewrites only the in-memory child row's ``parent_id`` to that UUID.
    Stored memories and the service response are not mutated.
    """
    assert purpose
    assert max_rounds >= 0
    assert max_expanded >= 0
    rows = memory.index(FromHarnessToMemoryToolIndexReq(scope=scope)).rows
    roots = [MemoryTreeNode(row=row) for row in rows if keep(row)]
    assert all(keep(node.row) for node in roots)

    expanded: set[str] = set()
    failures = 0
    for round_number in range(1, max_rounds + 1):
        remaining = max_expanded - len(expanded)
        if remaining <= 0:
            break
        available = [
            node
            for node in _visible_nodes(roots)
            if node.body is None and node.row.has_detail and node.row.kind != "act"
        ]
        if not available:
            break
        catalog = [_catalog_entry(node.row) for node in available]
        started_at = time.time()
        try:
            response = selector.select_expansion(
                FromHarnessToBrainToolSelectExpansionReq(
                    purpose=purpose,
                    situation=situation,
                    catalog=catalog,
                    expanded=sorted(expanded),
                    rounds_left=max_rounds - round_number + 1,
                    max_ids=remaining,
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
        valid_ids = {node.row.id for node in available}
        if (
            len(ids) > remaining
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

        by_id = {node.row.id: node for node in available}
        memory_response = memory.expand(FromHarnessToMemoryToolExpandReq(ids=ids))
        returned = {item.uuid: item for item in memory_response.items}
        expanded.update(ids)
        _record_expansion(
            trace,
            trace_meta,
            ids=ids,
            returned_count=len(returned),
            missing_count=len(memory_response.missing),
            body_characters=sum(len(item.content) for item in returned.values()),
        )
        for record_id in ids:
            item = returned.get(record_id)
            if item is None:
                continue
            node = by_id[record_id]
            children = [
                MemoryTreeNode(row=child.model_copy(update={"parent_id": node.row.id}))
                for child in _direct_child_rows(memory, node.row)
            ]
            replacement = MemoryTreeNode(
                row=node.row,
                body=_tree_body(item),
                children=children,
            )
            assert _replace_node(roots, replacement)

    visible_ids = {node.row.id for node in _visible_nodes(roots)}
    assert expanded <= visible_ids, "expanded ids must come from a visible selection catalog"
    assert all(keep(node.row) for node in roots)
    return roots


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


def _visible_nodes(roots: Sequence[MemoryTreeNode]) -> list[MemoryTreeNode]:
    ordered: list[MemoryTreeNode] = []

    def visit(node: MemoryTreeNode) -> None:
        ordered.append(node)
        for child in node.children:
            visit(child)

    for root in roots:
        visit(root)
    return ordered


def _replace_node(roots: list[MemoryTreeNode], replacement: MemoryTreeNode) -> bool:
    for index, node in enumerate(roots):
        if node.row.id == replacement.row.id:
            roots[index] = replacement
            return True
        if _replace_node(node.children, replacement):
            return True
    return False


def _tree_body(item: FromHarnessToMemoryToolRecallItem) -> TaskMemory | EpisodeMemory | RunMemory:
    body_type = {"task": TaskMemory, "episode": EpisodeMemory, "run": RunMemory}[item.kind]
    body = body_type.model_validate({**item.payload, "markdown": item.content})
    return body.model_copy(update={"first_frame": None, "last_frame": None})


def _catalog_entry(row: MemoryIndexRow) -> CatalogEntry:
    return CatalogEntry(
        id=row.id,
        kind=row.kind,
        goal=row.goal,
        headline=row.index.headline,
        keys=list(row.index.keys),
        summary=row.summary,
    )


def _direct_child_rows(memory: MemoryToolPort, row: MemoryIndexRow) -> list[MemoryIndexRow]:
    if row.kind == "run" and row.run_id:
        scope = {"run_id": row.run_id}
    elif row.kind == "episode" and row.episode_id:
        scope = {"episode_id": row.episode_id}
    else:
        return []
    rows = memory.index(FromHarnessToMemoryToolIndexReq(scope=scope)).rows
    if row.kind == "episode":
        return [child for child in rows if child.run_id == row.run_id]
    return rows


def _record_selection_calls(
    trace: TraceToolPort | None,
    trace_meta: dict[str, str | int] | None,
    calls: Sequence[object],
) -> None:
    if trace is None or not calls:
        return
    trace.append(
        FromHarnessToTraceToolAppendCallReq(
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
            FromHarnessToTraceToolAppendCallExhaustedReq(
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
            FromHarnessToTraceToolAppendReadSelectionReq(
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
            FromHarnessToTraceToolAppendReadExpansionReq(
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
        "source": "memory_reads.read_prior_siblings",
        "episode_id": "",
        "task_id": "",
        "step": 0,
    }


__all__ = [
    "BackgroundScope",
    "retrieve_background",
    "build_situation",
    "read_child_memory",
    "read_prior_siblings",
    "read_working_set",
]

BackgroundLevel = Literal["run", "episode", "task"]


@dataclass(frozen=True)
class BackgroundScope:
    campaign_id: str
    run_id: str
    episode_id: str = ""
    task_id: str = ""


_BACKGROUND_LEVELS: dict[BackgroundLevel, tuple[int, str]] = {
    "run": (2, "回忆本 campaign 中可用于规划本 run 的经验"),
    "episode": (3, "回忆本 run 中有助于选择本局任务的经验"),
    "task": (4, "回忆本局中有助于完成当前任务的经验"),
}


def _within(scope: str, prefix: str) -> bool:
    return scope == prefix or scope.startswith(prefix + "/")


def _background_bounds(level: BackgroundLevel, scope: BackgroundScope) -> tuple[str, str, str]:
    depth, purpose = _BACKGROUND_LEVELS[level]
    path = [
        f"campaign/{scope.campaign_id}",
        f"run/{scope.run_id}",
        f"episode/{scope.episode_id}",
        f"task/{scope.task_id}",
    ]
    return "/".join(path[: depth - 1]), "/".join(path[:depth]), purpose


def retrieve_background(
    memlab: MemlabToolPort,
    trace: TraceToolPort,
    *,
    level: BackgroundLevel,
    scope: BackgroundScope,
    situation: str,
    max_notes: int,
    meta: TraceMeta,
) -> list[RetrievedNote]:
    """Fetch once, enforce scope boundaries locally and trace the accepted and rejected IDs."""
    allowed, excluded, purpose = _background_bounds(level, scope)
    instructions = f"{purpose}。只读取 {allowed} 内的总结，排除 {excluded}，最多 {max_notes} 篇；相关的无作用域笔记也可保留。"
    started = time.time()
    gap = False
    try:
        result = memlab.retrieve(
            FromHarnessToMemlabToolRetrieveReq(task=situation, instructions=instructions)
        )
    except (McpToolError, McpTransportError, ValidationError) as error:
        gap = True
        result = FromHarnessToMemlabToolRetrieveResp(
            commit="", notes=[], reason="", usage={}, error=f"{type(error).__name__}: {error}"
        )
    notes: list[RetrievedNote] = []
    filtered: list[str] = []
    for note in result.notes:
        in_scope = not note.scope or (
            _within(note.scope, allowed) and not _within(note.scope, excluded)
        )
        if in_scope and len(notes) < max_notes:
            notes.append(note)
        else:
            filtered.append(note.id)
    trace.append(
        FromHarnessToTraceToolAppendReadSelectionReq(
            kind=TraceKind.READ_SELECTION,
            meta=meta,
            purpose=f"{level}.background",
            selection_round=1,
            selected_ids=[note.id for note in notes],
            selection_reason=result.reason,
            selection_source="memory_module",
            filtered_ids=filtered,
            usage=result.usage,
            error=result.error,
            memory_gap=gap,
            started_at=started,
            ended_at=time.time(),
        )
    )
    return notes
