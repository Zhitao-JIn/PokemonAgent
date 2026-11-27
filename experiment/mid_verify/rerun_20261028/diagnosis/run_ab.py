"""Run unchanged M4/M5 oracle sequences against archived and current world code."""

from __future__ import annotations

import argparse
import json
import runpy
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
DATASET_STATES = ROOT / "evals/agent_goal_run/dataset/v20261028_mid/states"
OLD_ROOT = ROOT / "experiment/mid_verify/old_code"


def position(console: object) -> dict[str, int]:
    from pokemon_agent.world.ram import W_X_COORD, W_Y_COORD

    return {
        "map_id": console.map_id(),
        "x": int(console.memory[W_X_COORD]),
        "y": int(console.memory[W_Y_COORD]),
    }


def active_sprites(console: object) -> list[dict[str, object]]:
    from pokemon_agent.world.ram import SPRITE_STRIDE, W_SPRITES

    memory = console.memory
    result = []
    for slot in range(1, 16):
        base = W_SPRITES + slot * SPRITE_STRIDE
        picture_id = int(memory[base])
        x, y = (
            int(memory[0xC205 + SPRITE_STRIDE * slot]) - 4,
            int(memory[0xC204 + SPRITE_STRIDE * slot]) - 4,
        )
        if picture_id and 0 <= x < 255 and 0 <= y < 255:
            result.append({"slot": slot, "id": picture_id, "xy": [x, y]})
    return result


def install_log(console_class: type, snapshot_fn: object) -> list[dict[str, object]]:
    events: list[dict[str, Any]] = []
    original = console_class.run_script
    if not getattr(console_class, "_diagnostic_frame_counter_installed", False):
        from pokemon_agent.world.pyboy_world import PRESS_FRAMES

        original_press = console_class.press
        original_tick = console_class.tick

        def counted_press(console: object, key: str) -> None:
            original_press(console, key)
            console._diagnostic_sim_frames = (
                getattr(console, "_diagnostic_sim_frames", 0) + PRESS_FRAMES
            )

        def counted_tick(console: object, frames: int) -> None:
            original_tick(console, frames)
            console._diagnostic_sim_frames = getattr(console, "_diagnostic_sim_frames", 0) + frames

        console_class.press = counted_press
        console_class.tick = counted_tick
        console_class._diagnostic_frame_counter_installed = True
    stack: list[dict[str, int]] = []

    def instrumented(console: object, name: str, args: dict[str, object]) -> object:
        event: dict[str, Any] = {
            "seq": len(events) + 1,
            "script": name,
            "args": args,
            "before": snapshot_fn(console),
            "before_npcs": active_sprites(console),
            "frame_start": getattr(console, "_diagnostic_sim_frames", 0),
        }
        events.append(event)
        state = {"start": event["frame_start"], "child_frames": 0}
        stack.append(state)
        try:
            result = original(console, name, args)
        except Exception as exc:
            event.update(
                error=f"{type(exc).__name__}: {exc}",
                scene=console.scene(),
                position=position(console),
                npcs=active_sprites(console),
                money=snapshot_fn(console)["money"],
                bag=snapshot_fn(console)["bag"],
                frames=0,
            )
            raise
        observations = [item.model_dump(mode="json") for item in result.observations]
        last = observations[-1] if observations else {}
        after = snapshot_fn(console)
        end_frames = getattr(console, "_diagnostic_sim_frames", 0)
        elapsed_frames = end_frames - state["start"]
        direct_frames = elapsed_frames - state["child_frames"]
        stack.pop()
        if stack:
            stack[-1]["child_frames"] += elapsed_frames
        event.update(
            code=result.code,
            scene=after["scene"],
            overlay=last.get("overlay"),
            dialog_text=last.get("dialog_text") or after.get("dialog_text", ""),
            options=last.get("options", after.get("options", [])),
            cursor=last.get("cursor", after.get("cursor", "")),
            position=position(console),
            npcs=active_sprites(console),
            money=after["money"],
            bag=after["bag"],
            frames=direct_frames,
            settled_false=sum(not item.get("settled", True) for item in observations),
        )
        return result

    console_class.run_script = instrumented
    return events


def run_m4(code_root: Path) -> dict[str, Any]:
    import pokemon_agent

    print(f"M4 package={pokemon_agent.__file__}", flush=True)
    mod = runpy.run_path(str(ROOT / "experiment/mid_verify/continue_m3_m4.py"))
    mod["STATES"] = DATASET_STATES
    mod["ROM"] = code_root / "assets/rom"
    verify = sys.modules["experiment.mid_verify.verify"]
    events = install_log(verify.CountingConsole, verify.snapshot)
    result = mod["m4"](include_clerk_check=True)
    return {"oracle": result, "decision_log": events}


def run_m5(code_root: Path) -> dict[str, Any]:
    import pokemon_agent

    print(f"M5 package={pokemon_agent.__file__}", flush=True)
    mod = runpy.run_path(str(ROOT / "experiment/mid_verify/rerun_20261028/rerun.py"))
    mod["STATES"] = DATASET_STATES
    mod["ROM"] = code_root / "assets/rom"
    verify = sys.modules["experiment.mid_verify.verify"]
    events = install_log(verify.CountingConsole, verify.snapshot)
    actions = [
        ("walk_to", {"x": 29, "y": 19, "max_steps": 120}),
        ("buy_item", {"item": "ANTIDOTE", "count": 1}),
        ("shop_quit", {}),
        ("exit_map", {"target_warp": -1}),
        ("walk_to", {"x": 20, "y": 26, "max_steps": 120}),
        ("open_menu_to", {"target": "ITEM"}),
        ("bag_use", {"item": "POTION", "pokemon": "PIDGEY"}),
        ("bag_use", {"item": "ANTIDOTE", "pokemon": "PIDGEY"}),
    ]
    try:
        result = mod["run_simple"]("m5_pidgey_poisoned.state", "M5-full", actions)
        return {"oracle": result, "decision_log": events}
    except AssertionError as exc:
        return {"oracle": {"failure": f"{type(exc).__name__}: {exc}"}, "decision_log": events}


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--code", choices=("old", "new"), required=True)
    parser.add_argument("--task", choices=("M4", "M5"), required=True)
    args = parser.parse_args()
    code_root = OLD_ROOT if args.code == "old" else ROOT
    sys.path.insert(0, str(code_root))
    result = run_m4(code_root) if args.task == "M4" else run_m5(code_root)
    path = OUT / f"{args.code}_{args.task.lower()}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "code": args.code,
                "task": args.task,
                "package_file": sys.modules["pokemon_agent"].__file__,
                "steps": result["oracle"].get("counts", {}).get("oracle_steps")
                if args.task == "M4"
                else result["oracle"].get("oracle_steps"),
                "predicate": result["oracle"].get("predicate_passed"),
                "final": result["oracle"].get("final"),
                "events": len(result["decision_log"]),
                "path": str(path),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
