"""动作决策 v16：固定规则、任务上下文与当前操作接口分层。"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path
from string import Template
from typing import Any

from ...interfaces.assembly import Compose
from ...records import ActRecord, TaskRecord
from ..fragments.goal.params import GoalParams
from ..fragments.human_note.params import HumanNoteParams
from ..fragments.knowledge.params import KnowledgeParams
from ..fragments.memory_records.params import MemoryParams
from ..fragments.prompt_layout.params import Block, PromptLayoutParams
from ..fragments.script_signature.params import ScriptSignatureParams
from ..fragments.task_frame.params import TaskFrameParams
from ..fragments.terrain_legend.params import TerrainLegendParams
from .params import DecideActionParams

_PARTS = dict(
    re.findall(
        r"<!-- part:(\w+) -->\n(.*?)\n<!-- endpart -->",
        Path(__file__).with_name("prompt.md").read_text(encoding="utf-8"),
        re.S,
    )
)
_LABELS = json.loads(_PARTS["labels"])
_NAVIGATION_SCRIPTS = frozenset({"walk_to", "walk_to_adjacent", "face_direction", "exit_map"})
_NAV_DATA_KEYS = frozenset(
    {"visible_exits", "target_exit_index", "target_cell", "reached_target", "steps_used"}
)


def _memory_lines(
    entries: Sequence[ActRecord | TaskRecord], mode: str, compose: Compose
) -> list[str]:
    """委托共享片段保留记录边界和相邻帧去重。"""
    return json.loads(
        compose("memory_records", MemoryParams(mode=mode, entries=list(entries), serialized=True))
    )


def _history(params: DecideActionParams, compose: Compose) -> str:
    """仅将与最新结果相同的末条结果移至独立块，不修改原始记忆。"""
    entries = list(params.memories)
    relocated = bool(
        entries and params.last_outcome is not None and entries[-1].outcome == params.last_outcome
    )
    if relocated:
        latest = entries[-1]
        changes = [] if latest.changes == params.last_changes else latest.changes
        entries[-1] = latest.model_copy(update={"outcome": None, "changes": changes})
    lines = _memory_lines(entries, "sequence", compose)
    if relocated:
        lines[-1] += _LABELS["history_reference"]
    return "\n\n".join(lines)


def _task_index(params: DecideActionParams, compose: Compose) -> str:
    """仅在存在背景记录时附索引证据说明。"""
    parts = _memory_lines(params.task_background, "index", compose)
    if params.task_directory:
        directory = json.dumps(
            [entry.model_dump(mode="json") for entry in params.task_directory],
            ensure_ascii=False,
            indent=2,
        )
        parts.append(_LABELS["directory"] + directory)
    return "\n\n".join([_PARTS["index_hint"], *parts]) if parts else ""


def _actions(params: DecideActionParams, compose: Compose) -> str:
    """按当前掩码展开接口，共同信封和按键语义只解释一次。"""
    navigation: list[str] = []
    business: list[str] = []
    for entry in params.space.entries:
        if entry.kind != "script" or not params.space.mask.get(entry.name, False):
            continue
        text = f"- {entry.name}\n  用途：{entry.description}\n"
        text += compose("script_signature", ScriptSignatureParams(entry=entry))
        if entry.return_description:
            text += f"\n  返回语义：{entry.return_description}"
        (navigation if entry.name in _NAVIGATION_SCRIPTS else business).append(text)
    parts = [_PARTS["interface_hint"]]
    if params.space.names:
        keys = ", ".join(params.space.names)
        parts.append(_LABELS["keys"] + keys + "\n" + _PARTS["button_help"])
    if navigation:
        parts.append(_LABELS["navigation"] + "\n\n".join(navigation))
    if business:
        parts.append(_LABELS["business"] + "\n\n".join(business))
    parts.append("按输出契约，仅返回一个动作 JSON。")
    return "\n\n".join(parts)


def _frame(params: DecideActionParams, compose: Compose) -> str:
    """现场只含事实及适用的字段读法，不混入工具列表。"""
    observation = params.observation
    frame = compose("task_frame", TaskFrameParams(observation=observation))
    facts = observation.facts
    has_terrain = facts.terrain_visible or facts.neighbor_cells or facts.landmarks
    has_terrain = has_terrain or facts.walk_map or facts.neighbors
    if (
        not observation.covered_by_script
        and observation.scene in {"walk", "shop"}
        and (facts.overlay or "none") == "none"
        and has_terrain
    ):
        frame += "\n\n" + Template(_PARTS["map_hint"]).substitute(
            terrain_legend=compose(
                "terrain_legend", TerrainLegendParams(meanings=params.terrain_meanings)
            )
        )
    if facts.screen or facts.options or facts.overlay in {"dialog", "choice"}:
        frame += "\n\n" + _PARTS["screen_hint"]
    return frame


def _outcome_text(block: dict[str, Any]) -> str:
    """导航结果仅去掉重复逐键观测，保留候选和其他返回字段。"""
    text = str(block.get("text", json.dumps(block, ensure_ascii=False, sort_keys=True)))
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        return text
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict) or "observations" not in data or not _NAV_DATA_KEYS & data.keys():
        return text
    data.pop("observations")
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _outcome(params: DecideActionParams) -> str:
    """最新工具结果和观察变化在现场后各展示一次。"""
    parts: list[str] = []
    if params.last_outcome is not None:
        outcome = params.last_outcome
        parts.extend(
            [
                _PARTS["result_hint"],
                _LABELS["outcome"].format(
                    outcome.is_error,
                    "\n".join(_outcome_text(block) for block in outcome.content),
                ),
            ]
        )
    if params.last_changes:
        parts.append(_LABELS["changes_header"])
        for change in params.last_changes:
            place = change.place
            location = f"{place.map_id}:{place.x}:{place.y}" if place else "-"
            obj = change.object.kind if change.object else "-"
            parts.append(
                _LABELS["change"].format(change.step, change.kind, location, obj, change.text)
            )
    return "\n".join(parts)


def _budgets(params: DecideActionParams) -> str:
    """仅投影各范围、单位和剩余额度，不推测缺失硬限。"""
    if not params.budget_context:
        return ""
    lines = [_PARTS["budget_hint"]]
    for entry in params.budget_context:
        kind = "父级建议" if entry.kind == "advisory" else "配置硬限"
        remaining = "不限" if entry.remaining is None else f"{entry.remaining:.2f}"
        lines.append(f"{kind} | 范围={entry.scope} | 单位={entry.unit} | 剩余={remaining}")
    return "\n".join(lines)


def assemble(params: DecideActionParams, compose: Compose) -> str:
    """前置：目标及动作空间非空、观测未终止；后置：三个层次按共享布局呈现。"""
    assert params.space.names or params.space.entries, "build_prompt() got an empty action space"
    assert not params.observation.done, "build_prompt() called on a finished episode"
    assert params.goals, "build_prompt() got an empty goal stack"
    blocks: dict[Block, str] = {
        Block.RULES: _PARTS["main"],
        Block.GOAL: compose(
            "goal", GoalParams(entries=list(reversed(params.goals)), current_index=0)
        ),
        Block.KNOWLEDGE: compose("knowledge", KnowledgeParams(entries=[params.knowledge]))
        if params.knowledge
        else "",
        Block.INDEX: _task_index(params, compose),
        Block.HISTORY: _history(params, compose),
        Block.FRAME: _frame(params, compose),
        Block.OUTCOME: _outcome(params),
        Block.BUDGET: _budgets(params),
        Block.HUMAN: compose("human_note", HumanNoteParams(note=params.human_note))
        if params.human_note.strip()
        else "",
        Block.ACTIONS: _actions(params, compose),
    }
    return compose("prompt_layout", PromptLayoutParams(blocks=blocks))
