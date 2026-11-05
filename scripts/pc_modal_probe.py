"""CP0 取证：加载钉死存档，按键并导出每一帧的 tile 行与 decode 结果。

一次性脚本，不参与运行时代码。用法：

    python scripts/pc_modal_probe.py --state <path> --keys a,down,a --tick 40 --out out.json

`--keys` 里的每一项依次按下；`--tick` 是每次按键后空等的帧数。
`--hold` 用来在某一帧上连读 N 帧统计 `▼` 的出现比例（G4）。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pokemon_agent.world.pyboy_world import GB_FPS, PRESS_FRAMES, PyBoyWorld  # noqa: E402
from pokemon_agent.world.scene import classify_scene  # noqa: E402
from pokemon_agent.world.screen_text import (  # noqa: E402
    BOX_TOP_LEFT,
    CHARMAP,
    DIALOG_TOP,
    overlay_of,
    read_screen_text,
    read_tiles,
)

ROM = Path(__file__).resolve().parents[1] / "assets" / "rom"


def digest(world: PyBoyWorld) -> dict[str, object]:
    """当前帧：decode 结果 + 关键结构位。"""
    text = read_screen_text(world._pyboy.memory)  # noqa: SLF001 - 取证脚本
    tiles = read_tiles(world._pyboy.memory)  # noqa: SLF001
    scene = classify_scene(text, world._pyboy.memory)  # noqa: SLF001
    return {
        "dialog_text": text.dialog_text,
        "options": text.options,
        "cursor": text.cursor,
        "has_cursor": text.has_cursor,
        "quantity_box": text.quantity_box,
        "strict_dialog": text.strict_dialog,
        "dialog_box": tiles[DIALOG_TOP][0] == BOX_TOP_LEFT,
        "dialog_row0_tile": tiles[DIALOG_TOP][0],
        "arrow": "▼" in text.screen,
        "overlay": overlay_of(text).value,
        "scene": scene.value,
        "screen": text.screen,
        "rows": [
            "".join(CHARMAP.get(t, ".") if t in CHARMAP else "." for t in row) for row in tiles
        ],
        "tiles": [list(row) for row in tiles],
    }


def press(world: PyBoyWorld, key: str, *, tick: int) -> None:
    world._pyboy.button(key, delay=PRESS_FRAMES)  # noqa: SLF001
    world.evolve(PRESS_FRAMES + tick)


def _stable_key(world: PyBoyWorld) -> tuple[object, ...]:
    text = read_screen_text(world._pyboy.memory)  # noqa: SLF001
    return (text.dialog_text, tuple(text.options), text.cursor, text.quantity_box)


def settle(world: PyBoyWorld, *, quiet: int = 20, limit: int = 400) -> None:
    """推进到 decode 字段连续 `quiet` 帧不变（箭头闪烁不影响判定）。"""
    last = _stable_key(world)
    stable = 0
    for _ in range(limit):
        world.evolve(1)
        now = _stable_key(world)
        stable = stable + 1 if now == last else 0
        last = now
        if stable >= quiet:
            return


def arrow_ratio(world: PyBoyWorld, *, frames: int) -> dict[str, object]:
    """在当前状态上连读 `frames` 帧，统计 `▼` 出现在屏上的比例。"""
    seen = 0
    samples: list[str] = []
    for _ in range(frames):
        text = read_screen_text(world._pyboy.memory)  # noqa: SLF001
        has = "▼" in text.screen
        seen += int(has)
        samples.append("1" if has else "0")
        world.evolve(1)
    return {
        "frames": frames,
        "arrow_frames": seen,
        "ratio": seen / frames,
        "sequence": "".join(samples),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", required=True)
    parser.add_argument("--keys", default="")
    parser.add_argument("--pre", type=int, default=0, help="读档后先空等 N 帧")
    parser.add_argument("--tick", type=int, default=GB_FPS)
    parser.add_argument("--settle", action="store_true", help="每次按键后等到 decode 字段稳定")
    parser.add_argument("--hold", type=int, default=0, help="在最后一个按键后连读 N 帧统计箭头")
    parser.add_argument("--out", default="")
    parser.add_argument("--save", default="", help="结束时把模拟器状态存到该路径")
    args = parser.parse_args()

    world = PyBoyWorld(str(ROM), state_path=args.state)
    world.reset()
    if args.pre:
        world.evolve(args.pre)
    frames: list[dict[str, object]] = [{"key": "<load>", **digest(world)}]
    for key in [k for k in args.keys.split(",") if k]:
        press(world, key, tick=args.tick)
        if args.settle:
            settle(world)
        frames.append({"key": key, **digest(world)})
    hold = arrow_ratio(world, frames=args.hold) if args.hold else None
    if args.save:
        world.save_state(args.save)
    world.stop()

    payload = {
        "state": args.state,
        "keys": args.keys,
        "tick": args.tick,
        "frames": frames,
        "hold": hold,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"wrote {args.out} ({len(frames)} frames)")
    else:
        print(text)


if __name__ == "__main__":
    main()
