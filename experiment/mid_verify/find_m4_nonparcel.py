"""Verify whether the M4 source save's first clerk interaction triggers a parcel event."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiment.mid_verify.verify import CountingConsole, snapshot  # noqa: E402
from pokemon_agent.world.pyboy_world import PyBoyWorld  # noqa: E402

OUT = ROOT / "experiment" / "mid_verify"
ROM = ROOT / "assets" / "rom"
STATE = (
    ROOT
    / "evals"
    / "agent_goal_run"
    / "dataset"
    / "v20261021_retest5"
    / "states"
    / "knowledge_shop_interaction.state"
)
FLAG_ADDRESS = 0xD74E


def take(c: object) -> object:
    s = snapshot(c)
    return {
        **s,
        "D74E": int(c.memory[FLAG_ADDRESS]),
        "D74E_bit1": int(bool(c.memory[FLAG_ADDRESS] & 2)),
        "item70_present": any(item == 70 for item, _ in s["bag_raw"]),
    }


def call(c: object, name: object, **args: object) -> object:
    before = take(c)
    result = c.run_script(name, args)
    return {
        "name": name,
        "args": args,
        "ok": result.ok,
        "code": result.code,
        "data": result.data,
        "before": before,
        "after": take(c),
        "observations": [o.model_dump(mode="json") for o in result.observations],
        "dialog": [o.dialog_text for o in result.observations if o.dialog_text],
        "keypresses": c.keypresses,
    }


def main() -> None:
    world = PyBoyWorld(str(ROM), state_path=str(STATE), speed=0)
    world.reset(
        task_id="M4-first-clerk-nonparcel",
        goal="Verify first clerk interaction does not trigger parcel",
        success_criteria="no parcel event",
        max_steps=200,
    )
    c = CountingConsole(world)
    try:
        start = take(c)
        movement = call(c, "walk_to", x=2, y=5, max_steps=40)
        facing = call(c, "face_direction", direction="west")
        interaction = call(c, "interact_facing")
        final = take(c)
        result = {
            "source_state": str(STATE.relative_to(ROOT)),
            "start": start,
            "movement": movement,
            "facing": facing,
            "first_clerk_interaction": interaction,
            "final": final,
            "counts": {
                "script_calls": len(c.script_calls),
                "keypresses": len(c.keypresses),
                "oracle_steps": len(c.script_calls) + len(c.keypresses),
            },
            "script_call_log": c.script_calls,
            "conclusion": "no_parcel_trigger"
            if not final["item70_present"] and final["scene"] == "shop_items"
            else "parcel_or_unexpected_state",
        }
        (OUT / "m4_nonparcel_verification.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(
            json.dumps(
                {
                    "conclusion": result["conclusion"],
                    "start": {
                        k: start[k]
                        for k in ("map_id", "x", "y", "scene", "D74E", "item70_present", "bag")
                    },
                    "interaction": {
                        "code": interaction["code"],
                        "dialog": interaction["dialog"],
                        "scene": interaction["after"]["scene"],
                        "D74E": interaction["after"]["D74E"],
                        "item70": interaction["after"]["item70_present"],
                        "bag": interaction["after"]["bag"],
                    },
                    "steps": result["counts"],
                },
                ensure_ascii=False,
            )
        )
    finally:
        world._pyboy.stop(False)


if __name__ == "__main__":
    main()
