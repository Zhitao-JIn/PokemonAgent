"""CP3 PC 脚本真机回放：在同一存档上直接调脚本定义，输出终态报告与关键世界读数。

用法：

    CP3_REPO_ROOT=<root> python scripts/cp3_pc_replay.py \
        --state <path> --case <name> [--pre a,a] [--out x.json]

`--case all` 跑 `CASES` 里的全部用例（每条都从同一存档重新 reset）。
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
from pokemon_agent.world.scripts.console_adapter import WorldConsoleAdapter  # noqa: E402
from pokemon_agent.world.scripts.definitions import run_definition  # noqa: E402
from pokemon_agent.world.scripts.scenes.common import bag_count, party  # noqa: E402
from pokemon_agent.world.scripts.scenes.pc import PC_SCRIPTS  # noqa: E402
from pokemon_agent.world.scripts.scenes.pc_readout import (  # noqa: E402
    BOX_NUM_MASK,
    W_CURRENT_BOX_NUM,
    _box,
    _pc_items,
)

ROM = ROOT / "assets" / "rom"
STATE = ROOT / "experiment/experiment_states/knowledge/knowledge_pc_save.state"

CASES: list[tuple[str, str, dict[str, str | int]]] = [
    ("withdraw_item_ok", "withdraw_item", {"item": "POTION", "quantity": 1}),
    ("withdraw_item_missing", "withdraw_item", {"item": "POKé BALL", "quantity": 1}),
    ("deposit_item_ok", "deposit_item", {"item": "POKé BALL", "quantity": 2}),
    ("deposit_key_item", "deposit_item", {"item": "TOWN MAP", "quantity": 1}),
    ("deposit_item_too_many", "deposit_item", {"item": "POKé BALL", "quantity": 9}),
    ("toss_item_ok", "toss_item", {"item": "POTION", "quantity": 1}),
    ("deposit_pokemon_ok", "deposit_pokemon", {"pokemon": "PIDGEY"}),
    ("withdraw_pokemon_missing", "withdraw_pokemon", {"pokemon": "MEW"}),
    ("change_box_ok", "change_box", {"n": 3}),
    ("change_box_range", "change_box", {"n": 13}),
    ("log_off", "log_off", {}),
]


class LoggedConsole(WorldConsoleAdapter):
    """记录实际按下的键（错误恢复里按的 B 也会记上）。"""

    def __init__(self, world: PyBoyWorld) -> None:
        super().__init__(world)
        self.keys: list[str] = []

    def press(self, key: str) -> None:
        self.keys.append(key)
        super().press(key)


def read_world(world: PyBoyWorld) -> dict[str, object]:
    """脚本收尾后的关键读数。"""
    mem = world._pyboy.memory  # noqa: SLF001
    return {
        "party": len(party(mem)),
        "box": len(_box(mem)),
        "box_number": (int(mem[W_CURRENT_BOX_NUM]) & BOX_NUM_MASK) + 1,
        "pc_items": len(_pc_items(mem)),
        "potion_in_bag": bag_count(mem, 20),
        "balls_in_bag": bag_count(mem, 4),
    }


def run_case(
    state: Path, script: str, args: dict[str, str | int], pre: list[str]
) -> dict[str, object]:
    """从存档起跑一条脚本，返回终态与关键读数。"""
    world = PyBoyWorld(str(ROM), state_path=str(state))
    world.reset()
    for key in pre:
        world._pyboy.button(key, delay=PRESS_FRAMES)  # noqa: SLF001
        world.evolve(PRESS_FRAMES + 90)
    before = read_world(world)
    console = LoggedConsole(world)
    result = run_definition(console, PC_SCRIPTS[script], dict(args))
    after = read_world(world)
    world.stop()
    return {
        "ok": result.ok,
        "code": result.code,
        "status": result.data.get("status"),
        "reason": result.data.get("reason"),
        "summary": result.data.get("summary"),
        "steps": len(result.data.get("steps") or []),
        "observations": len(result.observations),
        "keys": console.keys,
        "before": before,
        "after": after,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state", default=str(STATE))
    parser.add_argument("--case", default="all")
    parser.add_argument("--pre", default="")
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    pre = [key for key in args.pre.split(",") if key]
    selected = [case for case in CASES if args.case in ("all", case[0])]
    if args.case != "all" and not selected:
        parser.error(f"未知用例 {args.case}")
    results = {
        name: run_case(Path(args.state), script, case_args, pre)
        for name, script, case_args in selected
    }
    payload = {"state": args.state, "pre": pre, "package": str(ROOT), "results": results}
    text = json.dumps(payload, ensure_ascii=False, indent=1)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    for name, result in results.items():
        print(
            f"{name:24s} ok={result['ok']!s:5s} code={result['code']:24s} "
            f"status={result['status']!s:9s} steps={result['steps']:2d} "
            f"summary={str(result['summary'])[:40]!r}"
        )


if __name__ == "__main__":
    main()
