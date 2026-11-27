"""Clear the empirically identified parcel flag in an experiment-only save and retest V1."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from experiment.mid_verify.verify import CountingConsole, snapshot  # noqa: E402
from pokemon_agent.world.pyboy_world import PyBoyWorld  # noqa: E402
from pokemon_agent.world.scripts.engine import ScriptRun  # noqa: E402

OUT = ROOT / "experiment" / "mid_verify"
STATES = OUT / "states"
SOURCE = (
    ROOT
    / "evals"
    / "agent_goal_run"
    / "dataset"
    / "v20261021_retest5"
    / "states"
    / "knowledge_pokemon_center_enter.state"
)
ROM = ROOT / "assets" / "rom"
FLAG_ADDRESS = 0xD74E
FLAG_BIT = 1
FLAG_MASK = 1 << FLAG_BIT


def _dialog(result: object) -> list[str]:
    return [
        observation.dialog_text for observation in result.observations if observation.dialog_text
    ]


def _press(console: CountingConsole, key: str) -> dict[str, Any]:
    before = snapshot(console)
    start = len(console.keypresses)
    run = ScriptRun(
        console,
        budget=1,
        start_map_id=console.map_id(),
        start_pos=console.pos(),
    )
    run.press(key)
    return {
        "key": key,
        "before": before,
        "after": snapshot(console),
        "observations": [observation.model_dump(mode="json") for observation in run.observations],
        "keypresses": console.keypresses[start:],
    }


def create_derived_save() -> dict[str, Any]:
    STATES.mkdir(parents=True, exist_ok=True)
    path = STATES / "m1_parcel_flag_cleared.state"
    world = PyBoyWorld(str(ROM), speed=0)
    try:
        world.load_state(SOURCE.read_bytes())
        mem = world._pyboy.memory
        before = int(mem[FLAG_ADDRESS])
        after = before & ~FLAG_MASK
        if before & FLAG_MASK == 0:
            raise RuntimeError("M1 source does not have the inferred parcel flag set")
        mem[FLAG_ADDRESS] = after
        payload = world.save_state()
        path.write_bytes(payload)
        return {
            "source": str(SOURCE.relative_to(ROOT)),
            "path": str(path.relative_to(ROOT)),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "changed_ram": {
                "address": f"0x{FLAG_ADDRESS:04X}",
                "bit": FLAG_BIT,
                "mask": f"0x{FLAG_MASK:02X}",
                "before_byte": f"0x{before:02X}",
                "after_byte": f"0x{after:02X}",
                "before_bit": 1,
                "after_bit": 0,
            },
        }
    finally:
        world._pyboy.stop(False)


def run_v1b(state_path: Path) -> dict[str, Any]:
    world = PyBoyWorld(str(ROM), state_path=str(state_path), speed=0)
    world.reset(
        task_id="M1-V1b-parcel-flag-cleared",
        goal="V1 parcel handoff check",
        success_criteria="item 70 obtained",
        max_steps=120,
    )
    console = CountingConsole(world)
    calls: list[dict[str, Any]] = []
    direct_keys: list[dict[str, Any]] = []
    try:
        start = snapshot(console)
        entry_result = console.run_script("walk_to", {"x": 29, "y": 19, "max_steps": 120})
        calls.append(
            {
                "name": "walk_to",
                "args": {"x": 29, "y": 19, "max_steps": 120},
                "ok": entry_result.ok,
                "code": entry_result.code,
                "data": entry_result.data,
                "observations": [o.model_dump(mode="json") for o in entry_result.observations],
            }
        )
        entry = snapshot(console)
        wait_result = None
        if entry["scene"] != "dialog":
            wait_result = console.run_script(
                "wait_until_scene", {"scene": "dialog", "timeout_s": 10}
            )
            calls.append(
                {
                    "name": "wait_until_scene",
                    "args": {"scene": "dialog", "timeout_s": 10},
                    "ok": wait_result.ok,
                    "code": wait_result.code,
                    "data": wait_result.data,
                    "observations": [o.model_dump(mode="json") for o in wait_result.observations],
                }
            )

        transcript: list[str] = []
        offer_choice: dict[str, Any] | None = None
        while console.scene() == "dialog":
            advance = console.run_script("advance_dialog", {"max_presses": 30})
            transcript.extend(_dialog(advance))
            calls.append(
                {
                    "name": "advance_dialog",
                    "args": {"max_presses": 30},
                    "ok": advance.ok,
                    "code": advance.code,
                    "data": advance.data,
                    "observations": [o.model_dump(mode="json") for o in advance.observations],
                }
            )
            current = snapshot(console)
            if current["options"] == ["YES", "NO"]:
                offer_choice = current
                if current["cursor"] != "YES":
                    direct_keys.append(_press(console, "up"))
                direct_keys.append(_press(console, "a"))
                if len(direct_keys) > 2:
                    break
            elif not advance.ok:
                break
            if console.scene() == "dialog" and len(calls) > 8:
                break

        final = snapshot(console)
        item70 = any(item == "OAK's PARCEL" and count > 0 for item, count in final["bag"].items())
        _ = "\n".join(transcript)
        return {
            "status": "v1b_passed" if item70 else "v1b_not_triggered",
            "start": start,
            "entry": entry,
            "wait": None
            if wait_result is None
            else {"ok": wait_result.ok, "code": wait_result.code, "data": wait_result.data},
            "offer_choice": offer_choice,
            "transcript": transcript,
            "direct_keys": direct_keys,
            "final": final,
            "item70": item70,
            "script_calls": console.script_calls,
            "calls": calls,
            "keypresses": console.keypresses,
            "script_call_count": len(console.script_calls),
            "internal_keypress_count": len(console.keypresses),
            "oracle_steps": len(console.script_calls) + len(console.keypresses),
        }
    finally:
        world._pyboy.stop(False)


def main() -> None:
    derived = create_derived_save()
    result = run_v1b(ROOT / derived["path"])
    payload = {"derived_save": derived, "v1b": result}
    (OUT / "v1b_result.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": result["status"],
                "item70": result["item70"],
                "oracle_steps": result["oracle_steps"],
                "final_scene": result["final"]["scene"],
                "final_bag": result["final"]["bag"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
