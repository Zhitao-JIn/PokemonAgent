"""memory_records v7：叠层对话不摆出布局提示，没产生变化的按键明写出来。"""

from __future__ import annotations

import json
from typing import Any

from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.prompt import PromptGateway

PC_MENU = [
    ["SOMEONE's PC"],
    ["RED's PC"],
    ["PROF.OAK's PC"],
    ["LOG OFF"],
]
OPTIONS = ["SOMEONE's PC", "RED's PC", "PROF.OAK's PC", "LOG OFF"]


def _obs(
    *,
    step: int,
    overlay: str,
    dialog: str = "",
    cursor: str | None = None,
    options: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "step": step,
        "scene": "pc",
        "facts": {
            "overlay": overlay,
            "dialog_text": dialog,
            "options": options or [],
            "cursor": cursor,
            "option_grid": PC_MENU,
            "cursor_cell": [1, 0],
            "screen": "screen",
        },
    }


def _suspended(step: int) -> dict[str, Any]:
    """`Accessed my PC.` 盖在 PC 主菜单上，光标停在 RED's PC。"""
    return _obs(
        step=step, overlay="dialog", dialog="Accessed my PC.", cursor="RED's PC", options=OPTIONS
    )


def _advanced(step: int) -> dict[str, Any]:
    """推进一页之后的同一层：只有对话文字变了。"""
    return _obs(
        step=step,
        overlay="dialog",
        dialog="Accessed Item Storage System.",
        cursor="RED's PC",
        options=OPTIONS,
    )


def _active_menu(step: int) -> dict[str, Any]:
    """同一张主菜单，但这回是它自己在等按键。"""
    return _obs(step=step, overlay="choice", cursor="RED's PC", options=OPTIONS)


def _act(action: str, before: dict[str, Any], after: dict[str, Any], step: int) -> dict[str, Any]:
    return {
        "before": before,
        "action": action,
        "after": after,
        "step": step,
        "episode_id": "e",
    }


def _render(entries: list[dict[str, Any]], *, mode: str = "sequence") -> list[str]:
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)
    fragment = gateway._units["memory_records"]
    params = fragment.params_type.model_validate(
        {"mode": mode, "entries": entries, "serialized": True}
    )
    return json.loads(gateway._compose("memory_records", params))


def test_history_under_dialog_drops_the_layout_hint_and_marks_inactive_menu() -> None:
    block = _render([_act("up", _suspended(1), _suspended(2), 1)])[0]

    assert "上/下 移动光标" not in block
    assert "底层菜单（当前不活动）" in block
    assert "底层菜单光标（当前不活动）" in block
    assert "RED's PC" in block


def test_active_menu_still_renders_the_layout_hint() -> None:
    block = _render([_act("up", _active_menu(1), _active_menu(2), 1)])[0]

    assert "上/下 移动光标" in block
    assert "底层菜单（当前不活动）" not in block


def test_key_without_change_is_written_out_and_counted_when_repeated() -> None:
    entries = [
        _act("up", _suspended(1), _suspended(2), 1),
        _act("up", _suspended(2), _suspended(3), 2),
        _act("down", _suspended(3), _suspended(4), 3),
        _act("a", _suspended(4), _advanced(5), 4),
    ]
    blocks = _render(entries)

    assert "此键前后画面无变化" in blocks[0]
    assert "连续第" not in blocks[0]
    assert "连续第 2 次" in blocks[1]
    assert "此键前后画面无变化" in blocks[2]
    assert "连续第" not in blocks[2]
    assert "此键前后画面无变化" not in blocks[3]


def test_plain_mode_marks_a_single_noop_entry() -> None:
    block = _render([_act("up", _suspended(1), _suspended(2), 1)], mode="plain")[0]

    assert "此键前后画面无变化" in block
