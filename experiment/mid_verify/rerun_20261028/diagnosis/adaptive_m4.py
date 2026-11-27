"""Adaptive M4 oracle: choose NPC approach tiles from live sprite coordinates."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from run_ab import active_sprites, install_log  # noqa: E402

from experiment.mid_verify.verify import CountingConsole, snapshot  # noqa: E402
from pokemon_agent.world.pyboy_world import PyBoyWorld  # noqa: E402
from pokemon_agent.world.scripts.engine import ScriptRun  # noqa: E402

ROM = ROOT / "assets/rom"
STATES = ROOT / "evals/agent_goal_run/dataset/v20261028_mid/states"


def call(console: CountingConsole, name: str, **args: object) -> object:
    return console.run_script(name, args)


def npc(console: CountingConsole, picture_id: int) -> dict[str, Any]:
    found = [item for item in active_sprites(console) if item["id"] == picture_id]
    if len(found) != 1:
        raise RuntimeError(f"expected one NPC id={picture_id}; got {found}")
    return found[0]


def adjacent(console: CountingConsole, picture_id: int, max_attempts: int = 12) -> str:
    candidates = {
        "north": (0, -1, "south"),
        "south": (0, 1, "north"),
        "west": (-1, 0, "east"),
        "east": (1, 0, "west"),
    }
    for _ in range(max_attempts):
        target = npc(console, picture_id)
        x, y = target["xy"]
        px, py = console.pos().x, console.pos().y
        ordered = sorted(
            (
                (abs(px - (x + dx)) + abs(py - (y + dy)), (x + dx, y + dy), facing)
                for dx, dy, facing in candidates.values()
            ),
            key=lambda item: item[0],
        )
        retry = False
        for _, (tx, ty), _ in ordered:
            if console.is_npc(tx, ty):
                continue
            result = call(console, "walk_to", x=tx, y=ty, max_steps=60)
            current = npc(console, picture_id)
            if not result.ok:
                retry = True
                break
            x2, y2 = current["xy"]
            dx, dy = x2 - console.pos().x, y2 - console.pos().y
            if abs(dx) + abs(dy) == 1:
                if dx < 0:
                    return "west"
                if dx > 0:
                    return "east"
                if dy < 0:
                    return "north"
                return "south"
            retry = True
            break
        if not retry:
            raise RuntimeError(f"no walkable adjacent tile for NPC {picture_id} at {target['xy']}")
    raise RuntimeError(f"could not approach NPC {picture_id} after {max_attempts} live replans")


def dismiss(console: CountingConsole) -> list[dict[str, Any]]:
    result = []
    for _ in range(4):
        if not console.read().dialog_text:
            break
        before = snapshot(console)
        key_start = len(console.keypresses)
        run = ScriptRun(console, budget=1, start_map_id=console.map_id(), start_pos=console.pos())
        run.press("a")
        result.append(
            {
                "key": "a",
                "before": before,
                "observations": [item.model_dump(mode="json") for item in run.observations],
                "after": snapshot(console),
                "keypresses": console.keypresses[key_start:],
            }
        )
    return result


def main() -> None:
    world = PyBoyWorld(
        str(ROM), state_path=str(STATES / "knowledge_shop_interaction.state"), speed=0
    )
    world.reset(
        task_id="M4-adaptive-diagnosis",
        goal="M4",
        success_criteria="two customer lines, heal and buy",
        max_steps=1000,
    )
    console = CountingConsole(world)
    events = install_log(CountingConsole, snapshot)
    try:
        initial = snapshot(console)
        clerk = [
            call(console, "walk_to", x=2, y=5, max_steps=40),
            call(console, "face_direction", direction="west"),
            call(console, "interact_facing"),
        ]
        clerk_text = [o.dialog_text for o in clerk[-1].observations if o.dialog_text]
        clerk.append(call(console, "shop_quit"))

        customer_results = []
        for picture_id in (4, 7):
            direction = adjacent(console, picture_id)
            call(console, "face_direction", direction=direction)
            interaction = call(console, "talk_to_adjacent_npc", direction=direction)
            lines = [o.dialog_text for o in interaction.observations if o.dialog_text]
            customer_results.append(
                {
                    "picture_id": picture_id,
                    "interaction_direction": direction,
                    "interaction_code": interaction.code,
                    "lines": lines,
                    "dismiss": dismiss(console),
                    "npc_after": active_sprites(console),
                    "player_after": {
                        "map_id": console.map_id(),
                        "x": console.pos().x,
                        "y": console.pos().y,
                    },
                }
            )

        treatment_start = len(events)
        travel = call(console, "exit_map", target_warp=-1)
        center = call(console, "walk_to", x=23, y=25, max_steps=100)
        heal = call(console, "heal_at_center", max_steps=80)
        healed = snapshot(console)
        exit_center = call(console, "exit_map", target_warp=-1)
        shop = call(console, "walk_to", x=29, y=19, max_steps=100)
        purchase = call(console, "buy_item", item="ANTIDOTE", count=1)
        quit_shop = call(console, "shop_quit")
        final = snapshot(console)
        lines = [line for item in customer_results for line in item["lines"]]
        manual_observations = [
            observation
            for item in customer_results
            for press in item["dismiss"]
            for observation in press["observations"]
        ]
        expected = {"POTION": 1, "ANTIDOTE": 1}
        predicate = (
            "This shop sells many ANTIDOTEs." in lines
            and "No! POTIONs are all sold out." in lines
            and all(mon["hp"] == mon["max_hp"] for mon in healed["party"])
            and final["bag"].get("POTION") == expected["POTION"]
            and final["bag"].get("ANTIDOTE") == expected["ANTIDOTE"]
            and final["money"] == initial["money"] - 100
        )
        output = {
            "initial": initial,
            "clerk_lines": clerk_text,
            "customer_results": customer_results,
            "treatment": {
                "travel": travel.code,
                "center": center.code,
                "heal": heal.code,
                "exit_center": exit_center.code,
                "shop": shop.code,
                "purchase": purchase.code,
                "quit": quit_shop.code,
                "frames": sum(e.get("frames", 0) for e in events[treatment_start:]),
            },
            "healed": healed,
            "final": final,
            "predicate_passed": predicate,
            "script_calls": len(console.script_calls),
            "internal_keypresses": len(console.keypresses),
            "oracle_steps": len(console.script_calls) + len(console.keypresses),
            "map_changes": sum(
                1
                for a, b in zip(events, events[1:], strict=False)
                if a.get("position", {}).get("map_id") != b.get("position", {}).get("map_id")
            ),
            "settled_false": [
                observation
                for observation in [
                    *(o for c in console.script_calls for o in c.get("observations", [])),
                    *manual_observations,
                ]
                if not observation.get("settled", True)
            ],
            "decision_log": events,
        }
        (OUT / "adaptive_m4.json").write_text(
            json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(
            json.dumps(
                {
                    k: output[k]
                    for k in (
                        "predicate_passed",
                        "script_calls",
                        "internal_keypresses",
                        "oracle_steps",
                        "map_changes",
                        "treatment",
                        "settled_false",
                    )
                },
                ensure_ascii=False,
            )
        )
    finally:
        world._pyboy.stop(False)


if __name__ == "__main__":
    main()
