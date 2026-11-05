"""CP0 真机按键矩阵：三种 `Accessed …` 挂起帧与道具菜单上，各个键的真实响应。

用法：

    python scripts/pc_task_chain_matrix.py --out .tmp/pc_task_chain_cp0/matrix.json

流程沿用 `scripts/cp3_walkthrough.py`：读钉死存档 → 按键 → 用 `perceive_task` 的
`FrameObservation` 判前后是否变化。不调任何模型，不写任何生产代码。

每格都从同一存档重来：`reset()` 重新读档 → 入口前缀 → 起始状态的按键 →
记录「按前帧」→ 只按一个测试键 → 记录「按后帧」。

`assets/rom.ram` 会被模拟器改写：脚本在启动时留住原始字节，结束时哈希不一致就写回去。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CP0_REPO_ROOT") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

from cp3_walkthrough import press, settle  # noqa: E402

from pokemon_agent.world.pyboy_world import PyBoyWorld  # noqa: E402

ROM = ROOT / "assets" / "rom"
RAM = ROOT / "assets" / "rom.ram"
TICK = 90
"""与 `cp3_walkthrough.py --tick` 的默认值一致：按键后空等 90 帧再判。"""
PRE = 20
"""读档后先空等 20 帧，越过读档当帧的过渡画面（同 cp3 脚本的 `--pre`）。"""

SAVES: dict[str, str] = {
    "mid": "evals/agent_goal_run/dataset/v20261103_mid_composition/states/"
    "mid_pc_deposit_then_capture.state",
    "knowledge": "experiment/experiment_states/knowledge/knowledge_pc_save.state",
}
PREFIX: dict[str, list[str]] = {
    "mid": ["a", "a"],
    "knowledge": ["b"],
}
"""两个存档走到「PC 主菜单、光标 SOMEONE's PC」的入口前缀（CP0 勘查实测）。"""

STATES: dict[str, list[str]] = {
    "S1": ["down", "a"],
    "S2": ["down", "a", "a"],
    "S3": ["a"],
    "S3b": ["a", "a"],
    "S4": ["down", "a", "a", "a"],
}
"""`S3` 是 SOMEONE's PC 的第一页；`S3b` 是它的第二页，也就是 spec 第三节表里
用 “Accessed POKéMON Storage System.” 命名的那一帧——两者都是同一张主菜单上的挂起对话。"""
EXPECT: dict[str, str] = {
    "S1": "Accessed my PC.",
    "S2": "Accessed Item Storage System.",
    "S3": "Accessed someone's PC.",
    "S3b": "Accessed POKéMON Storage System.",
    "S4": "What do you want to do?",
}
"""实测文案：S3 这一页写的是 “Accessed someone's PC.”，第二页才是
“Accessed POKéMON Storage System.”。"""
KEYS: dict[str, list[str]] = {
    "S1": ["a", "b", "up", "down", "left", "right", "start"],
    "S2": ["a", "b", "up", "down", "left", "right", "start"],
    "S3": ["a", "b", "up", "down", "left", "right", "start"],
    "S3b": ["a", "b", "up", "down", "left", "right", "start"],
    "S4": ["b", "up", "down"],
}

CHANGE_FIELDS = ("place", "scene", "overlay", "cursor", "dialog_text")
"""停摆键的同口径字段（`Observation.stall_key()`）再加 scene。"""


def frame(world: PyBoyWorld) -> dict[str, object]:
    """这一帧的观测：停摆键字段 + 选项 + 整屏 + 谓词取值。"""
    observation = world.perceive_task().observation
    facts = observation.facts
    screen = facts.screen
    return {
        "place": observation.place.key if observation.place is not None else None,
        "scene": observation.scene.value,
        "overlay": facts.overlay_value,
        "cursor": facts.cursor or "",
        "dialog_text": facts.dialog_text,
        "options": list(facts.options),
        "cursor_cell": list(facts.cursor_cell) if facts.cursor_cell is not None else None,
        "solid_cursor": "▶" in screen,
        "hollow_cursor": "▷" in screen,
        "stall_key": observation.stall_key(),
        "menu_under_dialog": facts.overlay_value == "dialog" and bool(facts.options),
        "screen": screen,
    }


def changed_fields(before: dict[str, object], after: dict[str, object]) -> list[str]:
    """停摆键同口径的字段里，哪些变了。"""
    return [name for name in CHANGE_FIELDS if before[name] != after[name]]


def screen_changed(before: dict[str, object], after: dict[str, object]) -> bool:
    """整屏是否变了；`▼` 会闪烁，比较时抹掉。"""
    return str(before["screen"]).replace("▼", " ") != str(after["screen"]).replace("▼", " ")


def verdict(before: dict[str, object], after: dict[str, object]) -> str:
    """一格一个词：推进 / 无变化 / 光标移动 / 其它。"""
    changed = changed_fields(before, after)
    if not changed and not screen_changed(before, after):
        return "无变化"
    if changed and set(changed) <= {"cursor"}:
        return "光标移动"
    if "dialog_text" in changed:
        return "推进"
    return "其它"


def walk(world: PyBoyWorld, keys: list[str]) -> list[dict[str, object]]:
    """依次按键并记下每一帧。"""
    frames = []
    for key in keys:
        press(world, key, tick=TICK)
        settle(world)
        frames.append({"key": key, **frame(world)})
    return frames


def to_state(world: PyBoyWorld, save: str, state: str) -> list[dict[str, object]]:
    """从存档重来，走入口前缀与起始状态，返回途中的帧。"""
    world.reset()
    world.evolve(PRE)
    frames = [{"key": "<load>", **frame(world)}]
    frames += walk(world, PREFIX[save] + STATES[state])
    return frames


def run_cells(world: PyBoyWorld, save: str) -> list[dict[str, object]]:
    """每个起始状态 × 每个键一格；每格从同一存档重来。"""
    cells = []
    for state, keys in KEYS.items():
        for key in keys:
            to_state(world, save, state)
            before = frame(world)
            assert before["dialog_text"] == EXPECT[state], (
                f"{save}/{state} 未到达预期画面：{before['dialog_text']!r}"
            )
            press(world, key, tick=TICK)
            settle(world)
            after = frame(world)
            cells.append(
                {
                    "save": save,
                    "state": state,
                    "key": key,
                    "prefix": PREFIX[save] + STATES[state],
                    "changed": changed_fields(before, after),
                    "screen_changed": screen_changed(before, after),
                    "verdict": verdict(before, after),
                    "before": before,
                    "after": after,
                }
            )
    return cells


def run_recovery(world: PyBoyWorld, save: str) -> list[dict[str, object]]:
    """两条恢复路径：S1 → a,a,b；S3 → 最少几个 a 到宝可梦存储菜单。"""
    r1 = to_state(world, save, "S1")
    r1 += walk(world, ["a", "a", "b"])
    r1_terminal = r1[-1]

    r2 = to_state(world, save, "S3")
    pressed = PREFIX[save] + STATES["S3"]
    while "WITHDRAW PKMN" not in r2[-1]["options"] and len(pressed) < 8:
        r2 += walk(world, ["a"])
        pressed = pressed + ["a"]
    return [
        {
            "path": "R1",
            "save": save,
            "keys": PREFIX[save] + STATES["S1"] + ["a", "a", "b"],
            "frames": r1,
            "terminal": r1_terminal,
            "back_at_main_menu": r1_terminal["overlay"] == "choice"
            and r1_terminal["dialog_text"] == ""
            and r1_terminal["cursor"] == "SOMEONE's PC",
        },
        {
            "path": "R2",
            "save": save,
            "keys": pressed,
            "a_presses": len(pressed) - len(PREFIX[save]) - len(STATES["S3"]),
            "frames": r2,
            "terminal": r2[-1],
            "reached_storage": "WITHDRAW PKMN" in r2[-1]["options"],
        },
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="")
    parser.add_argument("--save", default="", help="只跑某个存档：mid / knowledge")
    args = parser.parse_args()

    original = RAM.read_bytes()
    original_hash = hashlib.sha256(original).hexdigest()
    cases: list[dict[str, object]] = []
    recoveries: list[dict[str, object]] = []

    for name, path in SAVES.items():
        if args.save and name != args.save:
            continue
        world = PyBoyWorld(str(ROM), state_path=str(ROOT / path))
        try:
            cases += run_cells(world, name)
            recoveries += run_recovery(world, name)
        finally:
            world.stop()

    now = RAM.read_bytes()
    payload: dict[str, object] = {
        "rom": str(ROM),
        "rom_sha256": hashlib.sha256(ROM.read_bytes()).hexdigest(),
        "ram_sha256_before": original_hash,
        "ram_sha256_after": hashlib.sha256(now).hexdigest(),
        "ram_restored": now != original,
        "tick": TICK,
        "press_frames": 10,
        "pre": PRE,
        "saves": {
            name: str(ROOT / path)
            for name, path in SAVES.items()
            if not args.save or name == args.save
        },
        "cells": cases,
        "recovery": recoveries,
    }
    if now != original:
        RAM.write_bytes(original)
        payload["ram_sha256_restored"] = hashlib.sha256(RAM.read_bytes()).hexdigest()

    text = json.dumps(payload, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text)

    for cell in cases:
        print(f"{cell['save']:9s} {cell['state']:4s} {cell['key']:5s} {cell['verdict']}")


if __name__ == "__main__":
    main()
