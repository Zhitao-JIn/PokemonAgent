"""task_frame v2：叠层对话标出输入归属，其余帧与 v1 逐字相同。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from _doubles.pc_modal_frames import frame_of

from pokemon_agent.prompt import PromptGateway
from pokemon_agent.world.screen_text import overlay_of

REGISTRY = Path(__file__).resolve().parents[2] / "pokemon_agent" / "prompt" / "registry.json"

OWNERSHIP = "- 对话持有按键：只有 a、b 推进对话；方向键与 start 此刻不响应。"
INACTIVE_CURSOR = "- 底层菜单光标（当前不活动）: "

FALSE_FRAMES = (
    "pc_main_menu_clean",
    "pc_item_menu",
    "pc_quantity_box",
    "bill_deposit_result",
    "pc_change_box_notice",
    "mart_buy_menu",
    "battle_menu",
)
TRUE_FRAMES = ("pc_accessed_item_storage", "pc_accessed_pokemon_storage")


def _gateway(tmp_path: Path, *, task_frame: str) -> PromptGateway:
    """把 task_frame 切到指定版本，其余照活动注册表。"""
    data = json.loads(REGISTRY.read_text(encoding="utf-8"))
    data["tasks"]["task_frame"] = {"active": task_frame}
    path = tmp_path / f"registry_{task_frame}.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return PromptGateway(path)


def _observation(name: str) -> dict[str, Any]:
    text = frame_of(name)
    return {
        "step": 0,
        "scene": "pc",
        "facts": {
            "overlay": overlay_of(text).value,
            "dialog_text": text.dialog_text,
            "options": text.options,
            "cursor": text.cursor or None,
            "option_grid": text.option_grid,
            "cursor_cell": text.cursor_cell,
            "option_annotations": text.option_details,
            "screen": text.screen,
            "map_id": 41,
        },
        "covered_by_script": True,
    }


def _render(gateway: PromptGateway, observation: dict[str, Any]) -> str:
    fragment = gateway._units["task_frame"]
    params = fragment.params_type.model_validate({"observation": observation})
    return gateway._compose("task_frame", params)


def test_predicate_false_frames_render_byte_identically_in_v1_and_v2(tmp_path: Path) -> None:
    old = _gateway(tmp_path, task_frame="v1")
    new = _gateway(tmp_path, task_frame="v2")

    for name in FALSE_FRAMES:
        observation = _observation(name)
        assert _render(old, observation) == _render(new, observation), name


def test_suspended_selection_marks_who_owns_the_keys(tmp_path: Path) -> None:
    new = _gateway(tmp_path, task_frame="v2")

    for name in TRUE_FRAMES:
        text = _render(new, _observation(name))
        assert OWNERSHIP in text, name
        assert INACTIVE_CURSOR in text, name
        assert "Accessed" in text, name


def test_v1_on_suspended_selection_has_no_ownership_line(tmp_path: Path) -> None:
    old = _gateway(tmp_path, task_frame="v1")

    for name in TRUE_FRAMES:
        text = _render(old, _observation(name))
        assert OWNERSHIP not in text, name
        assert "底层菜单光标（当前不活动）" not in text, name
        assert "- cursor: " in text, name


def test_v2_differs_from_v1_only_by_the_two_inserted_marks(tmp_path: Path) -> None:
    old = _gateway(tmp_path, task_frame="v1")
    new = _gateway(tmp_path, task_frame="v2")

    for name in TRUE_FRAMES:
        observation = _observation(name)
        before = _render(old, observation)
        after = _render(new, observation)
        restored = after.replace(OWNERSHIP + "\n", "").replace(INACTIVE_CURSOR, "- cursor: ")
        assert restored == before, name
