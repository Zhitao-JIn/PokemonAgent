"""PC 脚本入口的挂起选择：只有“挂起的正是本脚本要开的那台 PC”才沿用，其余不按键直接失败。

“Accessed …” 是已经选中某台 PC 的确认页——光标停在被选中的那一项上，再按一次 A 就进它的
子菜单。帧全部来自 `tests/_doubles/pc_modal_frames.py` 的真实冻结帧；控制台只有按 `a` 才推进。
"""

from __future__ import annotations

import pytest
from _doubles.pc_dialog_console import PcDialogConsole
from _doubles.pc_modal_frames import frame_of

from pokemon_agent.world.scripts.control_flow import Abort
from pokemon_agent.world.scripts.engine import ScriptRun
from pokemon_agent.world.scripts.execution_types import ScriptReason
from pokemon_agent.world.scripts.scenes import pc_steps
from pokemon_agent.world.scripts.scenes.pc import BILL_MENU


def _run(console: PcDialogConsole) -> ScriptRun:
    return ScriptRun(console, budget=10, start_map_id=41, start_pos=console.pos())


def test_a_pending_accessed_message_for_the_wanted_pc_is_pushed_without_reselecting() -> None:
    console = PcDialogConsole(["pc_accessed_pokemon_storage", "bill_menu"])

    pc_steps._open(_run(console), 0, BILL_MENU)

    assert console.keys == ["a"]
    assert console.pressed_at == [0]
    assert console.read().cursor == "WITHDRAW PKMN"


def test_a_pending_accessed_message_for_another_pc_aborts_without_pressing_any_key() -> None:
    console = PcDialogConsole(["pc_accessed_item_storage"])

    with pytest.raises(Abort) as caught:
        pc_steps._open(_run(console), 0, BILL_MENU)

    assert caught.value.code is ScriptReason.UNEXPECTED_SCREEN
    assert "RED's PC" in caught.value.reason
    assert "SOMEONE's PC" in caught.value.reason
    assert console.keys == []


def test_a_clean_main_menu_entry_chooses_then_pushes_the_message() -> None:
    console = PcDialogConsole(["pc_main_menu_clean", "pc_accessed_pokemon_storage", "bill_menu"])

    pc_steps._open(_run(console), 0, BILL_MENU)

    assert console.keys == ["a", "a"]
    assert console.pressed_at == [0, 1]


def test_an_unknown_dialog_over_the_menu_aborts_without_pressing_a() -> None:
    console = PcDialogConsole(["pc_item_menu"])

    with pytest.raises(Abort) as caught:
        pc_steps._open(_run(console), 0, BILL_MENU)

    assert caught.value.code is ScriptReason.UNEXPECTED_SCREEN
    assert "scene=pc" in caught.value.reason
    assert console.keys == []


def test_a_message_that_never_clears_aborts_with_the_screen_state_in_the_reason() -> None:
    console = PcDialogConsole(["pc_accessed_pokemon_storage"])

    with pytest.raises(Abort) as caught:
        pc_steps._open(_run(console), 0, BILL_MENU)

    assert caught.value.code is ScriptReason.UNEXPECTED_SCREEN
    assert len(console.keys) == 30
    for field in ("scene=", "overlay=", "dialog=", "options=", "cursor="):
        assert field in caught.value.reason


def test_back_to_is_false_under_the_stored_message_and_true_on_the_live_menu() -> None:
    stored = frame_of("bill_deposit_result")
    live = frame_of("bill_menu")

    assert pc_steps._back_to("DEPOSIT PKMN")(stored) is False
    assert pc_steps._back_to("DEPOSIT PKMN")(live) is True
