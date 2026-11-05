"""CP2：三角色读同一帧、规则文本只改该改的地方。

**越权守卫的口径**（spec C5，修订 `fa9a3c2`）：只扫**本次新增或改写的行**——用
`difflib.SequenceMatcher` 取新版相对旧版的 opcodes，把 `replace` / `insert` 段的新侧
行拼起来再匹配。继承自旧版的既有示例（`decompose v16` 里 22 处 PC 示例）不在守卫
范围：它们不是本检查点写的文字，改它们既超出允许清单，也与「其余逐字不动」冲突。

**匹配规则**：`\\bPC\\b`（大小写不敏感、按词边界——`NPC` / `APC` 这类不算）、
`RED's PC` / `SOMEONE's PC` / `BILL`，以及样本名（`mid_pc_` 前缀与两个已知样本全名）。
"""

from __future__ import annotations

import difflib
import re
from pathlib import Path

import pytest
from _doubles.pc_modal_frames import frame_of

from pokemon_agent.prompt import (
    DecideActionParams,
    DecomposeParams,
    JudgeParams,
    PromptGateway,
)
from pokemon_agent.world.screen_text import overlay_of

from .judge_layout_examples import params as judge_examples
from .layout_examples import examples

PROMPT_ROOT = Path(__file__).resolve().parents[2] / "pokemon_agent" / "prompt" / "tasks"

VERSIONS = {
    "decompose": ("v16", "v17"),
    "decide_action": ("v18", "v19"),
    "judge_success": ("v14", "v15"),
}

FORBIDDEN = (
    re.compile(r"\bPC\b", re.IGNORECASE),
    re.compile(r"RED's PC", re.IGNORECASE),
    re.compile(r"SOMEONE's PC", re.IGNORECASE),
    re.compile(r"\bBILL\b", re.IGNORECASE),
    re.compile(r"mid_pc_", re.IGNORECASE),
)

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
    gateway = PromptGateway(None)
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
    gateway = PromptGateway(None)
    params = gateway._units["task_frame"].params_type.model_validate({"observation": observation})
    return gateway._compose("task_frame", params)


def _edited_lines(old: str, new: str) -> list[str]:
    """新版相对旧版的新增/改写行（`replace` 与 `insert` 段的新侧）。"""
    old_lines, new_lines = old.splitlines(), new.splitlines()
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines)
    lines: list[str] = []
    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag in ("replace", "insert"):
            lines.extend(new_lines[j1:j2])
    return lines


@pytest.mark.parametrize("name", FRAMES)
def test_three_roles_render_the_same_frame_verbatim(name: str) -> None:
    observation = _observation(name)
    frame = _frame_text(observation)

    assert "对话持有按键" in frame
    for task, text in _three_renders(observation).items():
        assert frame in text, task


def test_rule_texts_carry_the_ownership_rule() -> None:
    decompose = _prompt("decompose", "v17")
    decide = _prompt("decide_action", "v19")
    judge = _prompt("judge_success", "v15")

    assert "对话盖在菜单上" in decompose and "按键归对话" in decompose
    assert "底层菜单的 `▶` 不是当前光标" in decide and "按键归对话" in decide
    assert "按键归对话" in judge
    assert "不得据底层 `▶` 认定某个选择已经发生" in judge


def test_no_change_marks_are_wired_into_decide_and_judge() -> None:
    decide = _prompt("decide_action", "v19")
    judge = _prompt("judge_success", "v15")

    assert "此键前后画面无变化" in decide and "换做法" in decide
    assert "此键前后画面无变化" in judge and "需要换做法" in judge


def test_decompose_keeps_the_single_action_rule_under_plain_dialog_only() -> None:
    text = _prompt("decompose", "v17")

    assert "它能按的键由屏幕上盖着什么决定：" not in text
    assert text.count("只有 `a`（推进一句）") == 1
    line = next(line for line in text.splitlines() if "只有 `a`（推进一句）" in line)
    assert line.startswith("- 单纯的对话框（屏幕上没有别的框、没有光标）")


def test_added_lines_have_no_sample_names_or_pc_vocabulary() -> None:
    for task, (old_version, new_version) in VERSIONS.items():
        added = _edited_lines(_prompt(task, old_version), _prompt(task, new_version))
        assert added, task
        for line in added:
            for pattern in FORBIDDEN:
                assert not pattern.search(line), f"{task}: {pattern.pattern!r} in {line!r}"


DECOMPOSE_EDITS = (
    (
        "键物理上都能按，但谁持有按键由屏幕上盖着什么决定：\n\n"
        "- 对话盖在菜单上（当前现场写明“对话持有按键”，同时还能看到选项和光标）：按键归对话。"
        "`a`、`b` 推进对话；`up` `down` `left` `right` `start` 此刻不响应；"
        "底下那份菜单要等对话结束后才重新持有按键；\n"
        "- 单纯的对话框（屏幕上没有别的框、没有光标）：只有 `a`（推进一句）；",
        "它能按的键由屏幕上盖着什么决定：\n\n"
        "- 单纯的对话框（屏幕上没有别的框、没有光标）：只有 `a`（推进一句）；",
    ),
    (
        "起步现场若写明“对话持有按键”（对话盖在菜单上），第一个相关 task 的 goal 以“先推进对话”"
        "开头；不得把对话底下残留的菜单描述成可以直接操作的“顶层菜单”。\n",
        "",
    ),
)

DECIDE_EDITS = (
    ("历史里标注“此键前后画面无变化”的键，在同一现场不要再按，换做法。\n", ""),
    ("对话盖着菜单时，底层菜单的 `▶` 不是当前光标（该菜单当前不活动），按键归对话。\n", ""),
)

JUDGE_EDITS = (
    (
        "  对话盖着菜单时按键归对话，底层菜单的光标不是当前光标；"
        "不得据底层 `▶` 认定某个选择已经发生。\n",
        "",
    ),
    (
        "  最近几步里同一个键被标注“此键前后画面无变化”（尤其连续标注）时，"
        "在 why 里指出这些按键没有产生进展、\n  不能算作推进的证据，并说明需要换做法。\n",
        "",
    ),
)

EDITS = {
    "decompose": DECOMPOSE_EDITS,
    "decide_action": DECIDE_EDITS,
    "judge_success": JUDGE_EDITS,
}


@pytest.mark.parametrize("task", sorted(EDITS))
def test_rewrites_are_exactly_the_declared_edits(task: str) -> None:
    old_version, new_version = VERSIONS[task]
    old = _prompt(task, old_version)
    new = _prompt(task, new_version)

    normalized = new
    for after, before in EDITS[task]:
        assert after in normalized, task
        normalized = normalized.replace(after, before)

    assert normalized == old
