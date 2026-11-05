"""CP3 真机界面走查：从钉死存档按键走到指定界面，记录 `dialog_over_menu` 并实测输入归属。

用法：

    python scripts/cp3_walkthrough.py --state <path> --keys a,down,a --tick 90 --probe --out <json>

`--probe` 在最后一帧上按 `down` 再按 `a`，用画面是否变化判断输入到底在菜单还是对话上。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CP3_REPO_ROOT") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(ROOT))

from pokemon_agent.world.pyboy_world import PRESS_FRAMES, PyBoyWorld  # noqa: E402
from pokemon_agent.world.ram import SCREEN_COLS, SCREEN_ROWS, W_TILEMAP  # noqa: E402
from pokemon_agent.world.scene import classify_scene  # noqa: E402
from pokemon_agent.world.screen_text import overlay_of, read_screen_text  # noqa: E402

ROM = ROOT / "assets" / "rom"


def digest(world: PyBoyWorld) -> dict[str, object]:
    """当前帧的 decode 结果与结构位。"""
    mem = world._pyboy.memory  # noqa: SLF001
    text = read_screen_text(mem)
    tiles = [
        [int(mem[W_TILEMAP + r * SCREEN_COLS + c]) for c in range(SCREEN_COLS)]
        for r in range(SCREEN_ROWS)
    ]
    flat = [tile for row in tiles for tile in row]
    return {
        "scene": classify_scene(text, mem).value,
        "overlay": overlay_of(text).value,
        "dialog_over_menu": text.dialog_over_menu,
        "dialog_text": text.dialog_text,
        "options": text.options,
        "cursor": text.cursor,
        "has_cursor": text.has_cursor,
        "hollow": 0xEC in flat,
        "quantity_box": text.quantity_box,
        "strict_dialog": text.strict_dialog,
        "screen": text.screen,
    }


def press(world: PyBoyWorld, key: str, *, tick: int) -> None:
    world._pyboy.button(key, delay=PRESS_FRAMES)  # noqa: SLF001
    world.evolve(PRESS_FRAMES + tick)


def settle(world: PyBoyWorld, *, quiet: int = 15, limit: int = 240) -> None:
    """推进到 decode 字段连续 `quiet` 帧不变，避免把打字动画当成按键效果。"""
    last = digest(world)
    stable = 0
    for _ in range(limit):
        world.evolve(1)
        now = digest(world)
        key = ("scene", "dialog_text", "options", "cursor")
        if all(now[k] == last[k] for k in key):
            stable += 1
        else:
            stable = 0
        last = now
        if stable >= quiet:
            return


def same(a: dict[str, object], b: dict[str, object]) -> bool:
    """画面是否没变；`▼` 会闪烁，比较时抹掉。"""
    keys = ("scene", "overlay", "dialog_text", "options", "cursor", "has_cursor")
    if any(a[key] != b[key] for key in keys):
        return False
    return str(a["screen"]).replace("▼", " ") == str(b["screen"]).replace("▼", " ")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", required=True)
    parser.add_argument("--keys", default="")
    parser.add_argument("--pre", type=int, default=20)
    parser.add_argument("--tick", type=int, default=90)
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    world = PyBoyWorld(str(ROM), state_path=args.state)
    world.reset()
    world.evolve(args.pre)
    frames: list[dict[str, object]] = [{"key": "<load>", **digest(world)}]
    for key in [k for k in args.keys.split(",") if k]:
        press(world, key, tick=args.tick)
        frames.append({"key": key, **digest(world)})
    probe: dict[str, object] = {}
    if args.probe:
        settle(world)
        before = digest(world)
        press(world, "down", tick=args.tick)
        settle(world)
        after_down = digest(world)
        press(world, "up", tick=args.tick)
        settle(world)
        after_up = digest(world)
        press(world, "a", tick=args.tick)
        settle(world)
        after_a = digest(world)
        moved = not same(before, after_down) or not same(after_down, after_up)
        has_menu = bool(before["options"]) or bool(before["cursor"])
        probe = {
            "down_changed": not same(before, after_down),
            "up_changed": not same(after_down, after_up),
            "a_changed": not same(after_up, after_a),
            "before": before,
            "after_down": after_down,
            "after_up": after_up,
            "after_a": after_a,
            "input": "menu"
            if (moved and has_menu)
            else ("dialog" if not same(after_up, after_a) else "unknown"),
        }
    world.stop()

    payload = {"state": args.state, "keys": args.keys, "frames": frames, "probe": probe}
    text = json.dumps(payload, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    last = frames[-1]
    print(
        f"{Path(args.state).name:40s} keys={args.keys!r:30s} "
        f"scene={last['scene']:14s} dom={last['dialog_over_menu']!s:5s} "
        f"ov={last['overlay']:7s} dlg={str(last['dialog_text'])[:30]!r}"
    )
    if args.probe:
        print(
            f"  probe -> input={probe['input']} "
            f"down_changed={probe['down_changed']} a_changed={probe['a_changed']}"
        )


if __name__ == "__main__":
    main()
