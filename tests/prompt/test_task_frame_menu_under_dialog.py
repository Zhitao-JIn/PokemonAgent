"""活动 task_frame 版本对叠层菜单标明按键归属。"""

from __future__ import annotations

from typing import Any

import pytest
from _doubles.pc_modal_frames import frame_of
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.prompt import PromptGateway
from pokemon_agent.world.screen_text import overlay_of

OWNERSHIP = "- 对话持有按键：只有 a、b 推进对话；方向键与 start 此刻不响应。"
INACTIVE_CURSOR = "- 底层菜单光标（当前不活动）: "
TRUE_FRAMES = ("pc_accessed_item_storage", "pc_accessed_pokemon_storage")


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


@pytest.mark.parametrize("name", TRUE_FRAMES)
def test_active_task_frame_marks_key_ownership(name: str) -> None:
    text = _render(PromptGateway(DEFAULT_PROMPT_REGISTRY), _observation(name))

    assert OWNERSHIP in text
    assert INACTIVE_CURSOR in text
    assert "Accessed" in text
