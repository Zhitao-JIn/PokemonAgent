"""CP3 误判扫描：在全部 trace 的 sense_frame 与全部钉死存档上算 `dialog_over_menu`。

用法：

    python scripts/cp3_scan.py --trace-root <dir> [--trace-root ...] \
        --states <dir> [--states ...] --out <json>

trace 事件没有 WRAM，只能按渲染后的屏幕算同一组结构位（行 12 是否以 `┌` 开头、
`▷`/`▶`、`│×`），R-A/R-B 与 `screen_text._dialog_over_menu` 同形；存档走真实 decode。
"""

from __future__ import annotations

import argparse
import glob
import io
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(os.environ.get("CP3_REPO_ROOT") or Path(__file__).resolve().parents[1])
sys.path.insert(0, str(ROOT))

from pokemon_agent.world.pyboy_world import PyBoyWorld  # noqa: E402
from pokemon_agent.world.screen_text import overlay_of, read_screen_text  # noqa: E402

ROM = ROOT / "assets" / "rom"


def trace_frame(facts: dict[str, object], scene: str | None) -> dict[str, object]:
    """按渲染屏幕算结构位（与 decode 判据同形）。"""
    screen = str(facts.get("screen") or "")
    lines = screen.splitlines()
    options = [str(option) for option in facts.get("options") or []]
    box = len(lines) > 12 and lines[12].startswith("┌")
    solid = bool(facts.get("cursor"))
    hollow = "▷" in screen
    quantity = "│×" in screen
    dex = scene == "pokemon_info"
    ra = box and solid and "LOG OFF" in options and any(o.endswith("PC") for o in options)
    rb = box and not solid and hollow
    hit = (ra or rb) and not quantity and not dex
    return {
        "box": box,
        "solid": solid,
        "hollow": hollow,
        "quantity": quantity,
        "dex": dex,
        "r_a": ra and not quantity and not dex,
        "r_b": rb and not quantity and not dex,
        "hit": hit,
        "scene": scene,
        "dialog_text": facts.get("dialog_text"),
        "options": options,
        "cursor": facts.get("cursor"),
    }


def scan_traces(root: str, counters: Counter, hits: list[dict[str, object]]) -> None:
    pattern = str(Path(root) / "**" / "trace" / "*.json")
    for path in glob.iglob(pattern, recursive=True):
        try:
            event = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if event.get("kind") != "sense_frame":
            continue
        try:
            content = json.loads(event.get("content") or "{}")
        except json.JSONDecodeError:
            continue
        facts = content.get("facts") or {}
        frame = trace_frame(facts, content.get("scene"))
        counters["sense_frame"] += 1
        counters[f"scene:{frame['scene']}"] += 1
        if frame["hit"]:
            counters["hit"] += 1
            hits.append({"source": "trace", "path": path, "seq": event.get("seq"), **frame})


def scan_states(root: str, counters: Counter, hits: list[dict[str, object]]) -> None:
    world = PyBoyWorld(str(ROM), state_path=None)
    world.reset()
    try:
        for path in sorted(glob.glob(str(Path(root) / "**" / "*.state"), recursive=True)):
            world._pyboy.load_state(io.BytesIO(Path(path).read_bytes()))  # noqa: SLF001
            world.evolve(2)
            mem = world._pyboy.memory  # noqa: SLF001
            text = read_screen_text(mem)
            counters["state"] += 1
            if text.dialog_over_menu:
                counters["state_hit"] += 1
                hits.append(
                    {
                        "source": "state",
                        "path": path,
                        "overlay": overlay_of(text).value,
                        "dialog_text": text.dialog_text,
                        "options": text.options,
                        "cursor": text.cursor,
                        "has_cursor": text.has_cursor,
                        "strict_dialog": text.strict_dialog,
                        "screen": text.screen,
                    }
                )
    finally:
        world.stop()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trace-root", action="append", default=[])
    parser.add_argument("--states", action="append", default=[])
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    counters: Counter = Counter()
    hits: list[dict[str, object]] = []
    for root in args.trace_root:
        scan_traces(root, counters, hits)
    for root in args.states:
        scan_states(root, counters, hits)

    payload = {"counters": dict(counters), "hits": hits}
    text = json.dumps(payload, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(json.dumps({k: v for k, v in counters.items()}, ensure_ascii=False, indent=1))
    print(f"hits={len(hits)}")


if __name__ == "__main__":
    main()
