"""judge_success v16：规则与材料来自共享片段，角色句单独成块。"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from ...interfaces.assembly import Compose
from ...ram_observation import RamObservationRecord
from ...records import (
    ActRecord,
    EpisodeRecord,
    RunRecord,
    TaskRecord,
)
from ..fragments.memory_records.params import MemoryParams
from ..fragments.memory_tree.params import MemoryTreeParams
from ..fragments.observation.params import ObservationParams
from ..fragments.prompt_layout.params import Block, PromptLayoutParams
from ..fragments.scope_material.params import ScopeMaterialParams
from ..fragments.scope_rules.params import ScopeRulesParams
from ..fragments.task_frame.params import TaskFrameParams
from .params import JudgeParams

_TEXT, _WORDS = (
    Path(__file__)
    .with_name("prompt.md")
    .read_text(encoding="utf-8")
    .split("\n<!-- labels -->\n", 1)
)
_ROLE = _TEXT.strip()
_LABELS = json.loads(_WORDS)


def _records(
    entries: Sequence[ActRecord | TaskRecord | EpisodeRecord | RunRecord],
    mode: str,
    compose: Compose,
) -> list[str]:
    """保留版本片段返回的逐条边界。"""
    return json.loads(
        compose("memory_records", MemoryParams(mode=mode, entries=list(entries), serialized=True))
    )


def _record(entry: ActRecord | TaskRecord | EpisodeRecord | RunRecord, compose: Compose) -> str:
    """单条正文，不省略相邻快照或结果。"""
    return _records([entry], "plain", compose)[0]


def memory_blocks(params: JudgeParams, compose: Compose) -> list[str]:
    """只渲染本层目标的历史证据，不渲染本层规划器的子目标表。"""
    blocks: list[str] = []
    blocks += [_LABELS["L003"].format(m.task_id, _record(m, compose)) for m in params.task_memories]
    blocks += [
        _LABELS["L004"].format(m.episode_id, _record(m, compose)) for m in params.episode_memories
    ]
    if params.task_background:
        tree = compose("memory_tree", MemoryTreeParams(nodes=params.task_background))
        blocks.append(_LABELS["L005"].format(tree))
    if params.episode_background:
        tree = compose("memory_tree", MemoryTreeParams(nodes=params.episode_background))
        blocks.append(_LABELS["L006"].format(tree))
    if params.run_background:
        tree = compose("memory_tree", MemoryTreeParams(nodes=params.run_background))
        blocks.append(_LABELS["L007"].format(tree))
    if params.observation is not None:
        blocks.append(
            _LABELS["L008"].format(
                compose(
                    "observation",
                    ObservationParams(observation=params.observation),
                )
            )
        )
    return blocks


def _ram_observations(entries: Sequence[RamObservationRecord]) -> str:
    """只渲染真实记录及来源，不从摘要推断数值。"""
    return "\n\n".join(
        _LABELS["L013"].format(
            i,
            entry.observed_at,
            entry.sequence,
            entry.source,
            entry.step,
            entry.event_id,
            entry.ram_json,
        )
        for i, entry in enumerate(entries, start=1)
    )


def _current(params: JudgeParams, compose: Compose) -> str:
    """保留显式当前观测；RAM 窗口在观测之后，无读数则不产生子项。"""
    parts: list[str] = []
    if params.observation is not None:
        parts.append(compose("task_frame", TaskFrameParams(observation=params.observation)))
    if params.ram_observations:
        parts.append(_LABELS["ram_title"] + "\n\n" + _ram_observations(params.ram_observations))
    return "\n\n".join(parts)


def assemble(params: JudgeParams, compose: Compose) -> str:
    """只准备各块正文；同层的总结任务读同一份规则与材料，角色句各不相同。"""
    material = json.loads(
        compose(
            "scope_material",
            ScopeMaterialParams(
                layer=params.layer,
                goal=params.goal,
                knowledge=params.knowledge,
                act_memories=params.act_memories,
                task_memories=params.task_memories,
                episode_memories=params.episode_memories,
                task_background=params.task_background,
                episode_background=params.episode_background,
                run_background=params.run_background,
            ),
        )
    )
    blocks: dict[Block, str] = {
        Block.RULES: compose("scope_rules", ScopeRulesParams(layer=params.layer)),
        Block.KNOWLEDGE: material["knowledge"],
        Block.GOAL: material["goal"],
        Block.INDEX: material["index"],
        Block.HISTORY: material["history"],
        Block.ROLE: _ROLE,
        Block.FRAME: _current(params, compose),
    }
    return compose("prompt_layout", PromptLayoutParams(blocks=blocks))


def history(params: JudgeParams, compose: Compose) -> list[str]:
    """BrainPort 仍接收完整单条历史与上层记忆块。"""
    return _records(params.act_memories, "plain", compose) + memory_blocks(params, compose)
