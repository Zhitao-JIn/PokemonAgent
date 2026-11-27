"""Shared working-set reads, single-row catch-up reads, and progressively expanded sibling trees."""

import time
from dataclasses import dataclass
from typing import Literal

from pydantic import ValidationError

from pokemon_agent.direct.interface import (
    MemlabToolPort,
    TraceToolPort,
)
from pokemon_agent.mcpclient import McpToolError, McpTransportError
from pokemon_agent.schemas.harness import (
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToMemlabToolRetrieveReq,
    FromHarnessToMemlabToolRetrieveResp,
    FromHarnessToTraceToolAppendReadSelectionReq,
    RetrievedNote,
    TraceMeta,
)
from pokemon_agent.world import FrameObservation, RamReadout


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


__all__ = [
    "BackgroundScope",
    "retrieve_background",
    "build_situation",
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
    instructions = (
        f"{purpose}。只读取 {allowed} 内的总结，排除 {excluded}，最多 {max_notes} "
        f"篇；相关的无作用域笔记也可保留。"
    )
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
