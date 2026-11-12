"""叠层对话谓词：对话盖着菜单时才成立，普通对话与活动菜单都不成立。"""

from __future__ import annotations

from _doubles.pc_modal_frames import frame_of
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY
from pydantic import BaseModel

from pokemon_agent.prompt import PromptGateway, menu_under_dialog
from pokemon_agent.world.screen_text import overlay_of


def _observation(facts: dict[str, object], *, scene: str = "pc") -> BaseModel:
    """用当前生效的 task_frame 契约造一帧观测（不直接 import 内部模型）。"""
    params = (
        PromptGateway(DEFAULT_PROMPT_REGISTRY)
        ._units["task_frame"]
        .params_type.model_validate(
            {
                "observation": {
                    "step": 0,
                    "scene": scene,
                    "facts": facts,
                    "covered_by_script": True,
                }
            }
        )
    )
    return params.observation


def _from_frame(name: str) -> BaseModel:
    """把一张冻结帧 decode 成观测。"""
    text = frame_of(name)
    return _observation(
        {
            "overlay": overlay_of(text).value,
            "dialog_text": text.dialog_text,
            "options": text.options,
            "cursor": text.cursor or None,
            "option_grid": text.option_grid,
            "cursor_cell": text.cursor_cell,
            "option_annotations": text.option_details,
            "screen": text.screen,
            "map_id": 41,
        }
    )


def test_dialog_over_a_menu_counts_as_menu_under_dialog() -> None:
    observation = _observation(
        {"overlay": "dialog", "dialog_text": "Accessed my PC.", "options": ["A", "B"]}
    )

    assert menu_under_dialog(observation) is True


def test_plain_dialog_without_options_is_not_menu_under_dialog() -> None:
    observation = _observation(
        {"overlay": "dialog", "dialog_text": "RED turned on the PC.", "options": []}
    )

    assert menu_under_dialog(observation) is False


def test_active_menu_is_not_menu_under_dialog() -> None:
    observation = _observation(
        {"overlay": "choice", "dialog_text": "", "options": ["A", "B"], "cursor": "A"}
    )

    assert menu_under_dialog(observation) is False


def test_no_overlay_is_not_menu_under_dialog() -> None:
    observation = _observation({"overlay": "none", "options": []})

    assert menu_under_dialog(observation) is False


def test_frozen_suspended_selection_frames_are_menu_under_dialog() -> None:
    for name in ("pc_accessed_item_storage", "pc_accessed_pokemon_storage"):
        assert menu_under_dialog(_from_frame(name)) is True, name


def test_frozen_dialog_and_menu_frames_are_not_menu_under_dialog() -> None:
    for name in (
        "bill_deposit_result",
        "pc_change_box_notice",
        "pc_main_menu_clean",
        "pc_item_menu",
        "mart_buy_menu",
        "battle_menu",
    ):
        assert menu_under_dialog(_from_frame(name)) is False, name
