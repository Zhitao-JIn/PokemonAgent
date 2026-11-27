"""当前活动版本在叠层对话时统一呈现按键归属。"""

from __future__ import annotations

from pathlib import Path

import pytest
from _doubles.pc_modal_frames import frame_of
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.prompt import (
    DecideActionParams,
    DecomposeParams,
    JudgeParams,
    PromptGateway,
)
from pokemon_agent.world.screen_text import overlay_of
from tests._doubles.prompt_examples.judge_layout_examples import params as judge_examples
from tests._doubles.prompt_examples.layout_examples import examples

PROMPT_ROOT = Path(__file__).resolve().parents[2] / "pokemon_agent" / "prompt" / "tasks"


FRAMES = ("pc_accessed_item_storage", "pc_accessed_pokemon_storage")


def _prompt(task: str, version: str) -> str:
    return (PROMPT_ROOT / task / version / "prompt.md").read_text(encoding="utf-8")


def _observation(name: str) -> dict[str, object]:
    """冻结帧 → 一帧观测（与 CP1 的测试同一构造方式）。"""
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


def _three_renders(observation: dict[str, object]) -> dict[str, str]:
    """同一帧分别经执行器、拆解器、判官渲染。"""
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)
    examples_ = examples()
    payloads = {
        "decide_action": (DecideActionParams, examples_["decide_action"]),
        "decompose": (DecomposeParams, examples_["decompose"]),
        "judge_success": (JudgeParams, judge_examples()["task"]),
    }
    rendered = {}
    for task, (cls, params) in payloads.items():
        raw = params.model_dump(mode="json")
        raw["observation"] = observation
        rendered[task] = gateway.render(task, cls.model_validate(raw)).text
    return rendered


def _frame_text(observation: dict[str, object]) -> str:
    gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)
    params = gateway._units["task_frame"].params_type.model_validate({"observation": observation})
    return gateway._compose("task_frame", params)


@pytest.mark.parametrize("name", FRAMES)
def test_three_roles_render_the_same_frame_verbatim(name: str) -> None:
    observation = _observation(name)
    frame = _frame_text(observation)

    assert "对话持有按键" in frame
    for task, text in _three_renders(observation).items():
        assert frame in text, task


def test_decompose_keeps_the_single_action_rule_under_plain_dialog_only() -> None:
    text = _prompt("decompose", "v19")

    assert "它能按的键由屏幕上盖着什么决定：" not in text
    assert text.count("只有 `a`（推进一句）") == 1
    line = next(line for line in text.splitlines() if "只有 `a`（推进一句）" in line)
    assert line.startswith("- 单纯的对话框（屏幕上没有别的框、没有光标）")
