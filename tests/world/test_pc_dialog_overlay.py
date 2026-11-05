"""叠层对话的活动层：盖在 PC 菜单上的消息把按键拿走，菜单自己的提示语不算。

`screen_text.dialog_over_menu` 的两条判据（R-A 主菜单、R-B 休眠菜单）用 CP0 冻结的
真实帧钉住；帧来自 `tests/_doubles/pc_modal_frames.py`，是 `wTileMap` 原样字节。
"""

from __future__ import annotations

import pytest
from _doubles.pc_modal_frames import memory_of

from pokemon_agent.world.interface import Facts
from pokemon_agent.world.screen_text import overlay_of, read_screen_text
from pokemon_agent.world.task_perception import observe_task


def test_a_pc_main_menu_under_a_message_box_hands_the_keys_to_the_dialog() -> None:
    memory = memory_of("pc_accessed_item_storage")

    text = read_screen_text(memory)

    assert text.dialog_over_menu is True
    assert overlay_of(text) is Facts.Overlay.DIALOG
    assert text.options == ["SOMEONE's PC", "RED's PC", "PROF.OAK's PC", "LOG OFF"]
    assert text.cursor == "RED's PC"


def test_a_pc_main_menu_without_a_message_box_is_a_choice() -> None:
    memory = memory_of("pc_main_menu_clean")

    text = read_screen_text(memory)

    assert text.dialog_over_menu is False
    assert overlay_of(text) is Facts.Overlay.CHOICE


@pytest.mark.parametrize(
    "name", ["pc_item_menu", "bill_menu", "pc_item_list", "bill_party_list", "bill_box_list"]
)
def test_pc_submenus_with_their_own_prompt_text_stay_choices(name: str) -> None:
    memory = memory_of(name)

    text = read_screen_text(memory)

    assert text.dialog_text
    assert text.dialog_over_menu is False
    assert overlay_of(text) is Facts.Overlay.CHOICE


def test_a_mart_menu_with_its_greeting_stays_a_choice() -> None:
    memory = memory_of("mart_buy_menu")

    text = read_screen_text(memory)

    assert text.options == ["BUY", "SELL", "QUIT"]
    assert text.dialog_over_menu is False
    assert overlay_of(text) is Facts.Overlay.CHOICE


def test_a_yes_no_box_with_its_question_stays_a_choice() -> None:
    memory = memory_of("pc_change_box_yes_no")

    text = read_screen_text(memory)

    assert text.options == ["YES", "NO"]
    assert text.dialog_over_menu is False
    assert overlay_of(text) is Facts.Overlay.CHOICE


def test_a_quantity_box_stays_a_choice() -> None:
    memory = memory_of("pc_quantity_box")

    text = read_screen_text(memory)

    assert text.quantity_box is True
    assert text.dialog_over_menu is False
    assert overlay_of(text) is Facts.Overlay.CHOICE


@pytest.mark.parametrize("name", ["bill_deposit_result", "pc_change_box_notice"])
def test_a_dormant_menu_under_a_result_message_hands_the_keys_to_the_dialog(name: str) -> None:
    memory = memory_of(name)

    text = read_screen_text(memory)

    assert text.has_cursor is False
    assert text.dialog_over_menu is True
    assert overlay_of(text) is Facts.Overlay.DIALOG


def test_a_pc_frame_under_a_message_reports_overlay_dialog_and_keeps_the_menu_options() -> None:
    memory = memory_of("pc_accessed_item_storage")

    perceived = observe_task(
        None, read_screen_text(memory), b"", memory=memory, rom=b"", closed=False
    )

    facts = perceived.observation.facts
    assert facts.overlay is Facts.Overlay.DIALOG
    assert facts.options == ["SOMEONE's PC", "RED's PC", "PROF.OAK's PC", "LOG OFF"]
    assert facts.cursor == "RED's PC"
    assert facts.dialog_text == "Accessed Item Storage System."
    assert "Accessed Item" in facts.screen and "Storage System." in facts.screen
