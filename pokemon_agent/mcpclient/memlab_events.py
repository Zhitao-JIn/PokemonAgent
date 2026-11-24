"""ActMemory 与模块事件互转（spec P3），以及作用域路径的拼装与拆解。

作用域路径的层级名与 `domain.yaml` 的 `levels` 逐项一致：
`campaign/<c>/run/<r>/episode/<e>/task/<t>`；act 事件落在 task 叶单元。
"""

from __future__ import annotations

import re
from datetime import UTC, datetime

from pokemon_agent.memory.facts import task_facts
from pokemon_agent.schemas.memory import ActMemory

from .memlab_tool import MemoryEvent

LEVELS: tuple[str, ...] = ("campaign", "run", "episode", "task")
ACT_KIND = "act"
_FRAME_FIELDS = frozenset({"before_frame", "after_frame"})
_BAD_VALUE = re.compile(r"[\s/]")


class ScopeValueInvalid(ValueError):
    """作用域路径的值为空、含空白或 `/`，或路径的层级名与 `LEVELS` 不符。"""


# ---- 作用域路径 ----


def scope_path(*values: str) -> str:
    """按 `LEVELS` 的前缀拼作用域路径；值不合法时抛 `ScopeValueInvalid`。"""
    assert 1 <= len(values) <= len(LEVELS), f"scope needs 1..{len(LEVELS)} values"
    for value in values:
        if not value or _BAD_VALUE.search(value):
            raise ScopeValueInvalid(f"scope value {value!r} is empty or has space or '/'")
    return "/".join(f"{level}/{value}" for level, value in zip(LEVELS, values, strict=False))


def scope_values(scope: str) -> list[str]:
    """拆出作用域路径上各层的值；层级名不是 `LEVELS` 的前缀时抛 `ScopeValueInvalid`。"""
    parts = scope.split("/")
    names, values = parts[0::2], parts[1::2]
    if len(parts) % 2 or not names or tuple(names) != LEVELS[: len(names)]:
        raise ScopeValueInvalid(f"scope {scope!r} does not follow levels {LEVELS}")
    rebuilt = scope_path(*values)
    assert rebuilt == scope, "scope_values must invert scope_path"
    return values


def act_scope(act: ActMemory, campaign_id: str) -> str:
    """一条 ActMemory 所在的 task 叶单元路径。"""
    return scope_path(campaign_id, act.run_id, act.episode_id, act.task_id)


def act_event_id(run_id: str, episode_id: str, step: int) -> str:
    """act 事件的 id：`act:<run_id>:<episode_id>:<step>`。"""
    return f"act:{run_id}:{episode_id}:{step}"


# ---- 转换 ----


def act_to_event(act: ActMemory, campaign_id: str, occurred_at: str | None = None) -> MemoryEvent:
    """ActMemory → 事件：`text` 为紧凑可读文本，`payload` 为去掉两帧的 `model_dump`。

    `occurred_at` 可由离线转换指定（ISO 8601）；缺省使用当前 UTC 时间。
    """
    # 步骤 1：坐标
    scope = act_scope(act, campaign_id)
    # 步骤 2：正文与载荷
    payload = act.model_dump(mode="json", exclude=set(_FRAME_FIELDS))
    event = MemoryEvent(
        id=act_event_id(act.run_id, act.episode_id, act.step),
        scope=scope,
        seq=act.step,
        kind=ACT_KIND,
        text=act_text(act),
        payload=payload,
        occurred_at=occurred_at or datetime.now(UTC).isoformat(),
    )
    assert not _FRAME_FIELDS & event.payload.keys(), "event payload must not carry frames"
    return event


def event_to_act(event: MemoryEvent) -> ActMemory:
    """事件 → ActMemory；两帧还原为 `None`。"""
    assert event.kind == ACT_KIND, f"event {event.id!r} is not an act event"
    act = ActMemory.model_validate({**event.payload, "before_frame": None, "after_frame": None})
    assert act_event_id(act.run_id, act.episode_id, act.step) == event.id, "id/payload mismatch"
    return act


# ---- 文本渲染 ----


def act_text(act: ActMemory) -> str:
    """渲染一条 act 的紧凑文本：动作、地点、朝向、场景、对话、选项、变化与战斗切换。

    不含 `screen` 全文与帧图。变化取自相邻观察的机械差异（含金钱、背包、队伍）。
    """
    before, after = act.before, act.after
    lines = [
        f"动作：{act.action}",
        f"地点：{_place(before)} → {_place(after)}",
        f"朝向：{before.facts.facing or '-'} → {after.facts.facing or '-'}",
        f"场景：{_scene(before)} → {_scene(after)}",
    ]
    if before.facts.dialog_text:
        lines.append(f"对话：{_one_line(before.facts.dialog_text)}")
    if before.facts.options:
        lines.append(f"选项：{' | '.join(before.facts.options)}")
    if after.facts.dialog_text and after.facts.dialog_text != before.facts.dialog_text:
        lines.append(f"对话：{_one_line(after.facts.dialog_text)}")
    if after.facts.options and after.facts.options != before.facts.options:
        lines.append(f"选项：{' | '.join(after.facts.options)}")
    for fact in task_facts([act], act.task_id, act.episode_id):
        lines.append(f"变化：{_one_line(fact.text)}")
    battle = _battle_switch(before, after)
    if battle:
        lines.append(f"战斗：{battle}")
    return "\n".join(lines)


def _place(observation: ActMemory.Observation) -> str:
    place = observation.place
    return "?" if place is None else f"map {place.map_id} ({place.x},{place.y})"


def _scene(observation: ActMemory.Observation) -> str:
    return f"{observation.scene or '-'}/{observation.facts.overlay or '-'}"


def _one_line(text: str) -> str:
    return " / ".join(line for line in text.splitlines() if line.strip())


def _battle_switch(before: ActMemory.Observation, after: ActMemory.Observation) -> str:
    if before.ram is None or after.ram is None or before.ram.in_battle == after.ram.in_battle:
        return ""
    return f"{_flag(before.ram.in_battle)} → {_flag(after.ram.in_battle)}"


def _flag(value: bool) -> str:
    return "是" if value else "否"


__all__ = [
    "ACT_KIND",
    "LEVELS",
    "ScopeValueInvalid",
    "act_event_id",
    "act_scope",
    "act_text",
    "act_to_event",
    "event_to_act",
    "scope_path",
    "scope_values",
]
