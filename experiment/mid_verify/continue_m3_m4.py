"""Continue the independent M3 and M4 simulator checks after the parcel ruling."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from experiment.mid_verify.verify import CountingConsole, snapshot  # noqa: E402
from pokemon_agent.world.pyboy_world import PyBoyWorld  # noqa: E402
from pokemon_agent.world.scripts.engine import ScriptRun  # noqa: E402

OUT = ROOT / "experiment" / "mid_verify"
ROM = ROOT / "assets" / "rom"
STATES = ROOT / "evals" / "agent_goal_run" / "dataset" / "v20261021_retest5" / "states"


def start(state: Path, tag: str) -> object:
    world = PyBoyWorld(str(ROM), state_path=str(state), speed=0)
    world.reset(
        task_id=tag, goal="M3/M4 verification", success_criteria="intent predicate", max_steps=1000
    )
    return world, CountingConsole(world)


def call(c: object, name: object, **args: object) -> object:
    before = snapshot(c)
    result = c.run_script(name, args)
    after = snapshot(c)
    return {
        "name": name,
        "args": args,
        "ok": result.ok,
        "code": result.code,
        "data": result.data,
        "before": before,
        "after": after,
        "dialog": [o.dialog_text for o in result.observations if o.dialog_text],
        "observations": [o.model_dump(mode="json") for o in result.observations],
    }


def dismiss_customer_text(c: object) -> object:
    from pokemon_agent.world.scripts.engine import ScriptRun

    keys = []
    observations = []
    for _ in range(4):
        if not c.read().dialog_text:
            break
        run = ScriptRun(c, budget=1, start_map_id=c.map_id(), start_pos=c.pos())
        run.press("a")
        keys.append("a")
        observations.extend(o.model_dump(mode="json") for o in run.observations)
    return {"keys": keys, "observations": observations, "after": snapshot(c)}


def m4(include_clerk_check: bool = False) -> object:
    w, c = start(STATES / "knowledge_shop_interaction.state", "M4-full-oracle")
    try:
        initial = snapshot(c)
        transcript = []
        calls = []
        clerk_check = None
        if include_clerk_check:
            calls.append(call(c, "walk_to", x=2, y=5, max_steps=40))
            calls.append(call(c, "face_direction", direction="west"))
            calls.append(call(c, "interact_facing"))
            clerk_frame = snapshot(c)
            clerk_check = {
                "interaction": calls[-1],
                "D74E": int(c.memory[0xD74E]),
                "item70_present": "OAK's PARCEL" in clerk_frame["bag"],
                "frame": clerk_frame,
            }
            calls.append(call(c, "shop_quit"))
            calls.append(call(c, "walk_to", x=3, y=5, max_steps=40))
        calls.append(call(c, "walk_to", x=5, y=6, max_steps=60))
        calls.append(call(c, "face_direction", direction="south"))
        calls.append(call(c, "talk_to_adjacent_npc", direction="south"))
        transcript.extend(calls[-1]["dialog"])
        dismiss_second = dismiss_customer_text(c)
        after_second = snapshot(c)
        calls.append(call(c, "walk_to", x=3, y=5, max_steps=60))
        calls.append(call(c, "walk_to", x=3, y=4, max_steps=60))
        calls.append(call(c, "face_direction", direction="north"))
        calls.append(call(c, "talk_to_adjacent_npc", direction="north"))
        transcript.extend(calls[-1]["dialog"])
        dismiss_first = dismiss_customer_text(c)
        after_first = snapshot(c)
        calls.append(call(c, "exit_map", target_warp=-1))
        calls.append(call(c, "walk_to", x=23, y=25, max_steps=100))
        calls.append(call(c, "heal_at_center", max_steps=80))
        healed = snapshot(c)
        calls.append(call(c, "exit_map", target_warp=-1))
        calls.append(call(c, "walk_to", x=29, y=19, max_steps=100))
        calls.append(call(c, "buy_item", item="ANTIDOTE", count=1))
        calls.append(call(c, "shop_quit"))
        final = snapshot(c)
        start_bag = initial["bag"]
        expected_bag = dict(start_bag)
        expected_bag["ANTIDOTE"] = expected_bag.get("ANTIDOTE", 0) + 1
        predicate = (
            "No! POTIONs are all sold out." in " ".join(transcript)
            and "This shop sells many ANTIDOTEs." in " ".join(transcript)
            and all(m["hp"] == m["max_hp"] for m in healed["party"])
            and final["bag"] == expected_bag
            and final["money"] == initial["money"] - 100
            and (
                not include_clerk_check
                or (
                    clerk_check is not None
                    and not clerk_check["item70_present"]
                    and clerk_check["D74E"] == 0x03
                    and clerk_check["frame"]["scene"] == "shop_items"
                )
            )
        )
        return {
            "initial": initial,
            "calls": calls,
            "transcript": transcript,
            "clerk_nonparcel_check": clerk_check,
            "after_first_customer": after_first,
            "after_second_customer": after_second,
            "dismiss_first": dismiss_first,
            "dismiss_second": dismiss_second,
            "healed_checkpoint": healed,
            "final": final,
            "predicate_passed": predicate,
            "counts": {
                "script_calls": len(c.script_calls),
                "keypresses": len(c.keypresses),
                "oracle_steps": len(c.script_calls) + len(c.keypresses),
            },
            "script_call_log": c.script_calls,
            "keypress_log": c.keypresses,
        }
    finally:
        w._pyboy.stop(False)


def m3() -> object:
    path = OUT / "states" / "m3_bulbasaur_half_hp.state"
    w, c = start(path, "M3-full-oracle-retry")
    try:
        initial = snapshot(c)
        calls = [
            call(c, "battle_fight", move="TACKLE"),
            call(c, "battle_use_item", item="POKé BALL"),
        ]
        nickname = snapshot(c)
        naming_keys = []
        naming = None
        if nickname["options"] == ["YES", "NO"]:
            run = ScriptRun(c, budget=2, start_map_id=c.map_id(), start_pos=c.pos())
            run.press("down")
            naming_keys.append("down")
            run.press("a")
            naming_keys.append("a")
            naming = {
                "keys": naming_keys,
                "observations": [o.model_dump(mode="json") for o in run.observations],
                "after": snapshot(c),
            }
        post_capture = snapshot(c)
        terrain = c.terrain().model_dump(mode="json")
        # The map table marks Route 1's north edge as exit 0. Ask walk_to to reach
        # the north-side boundary and record whether the existing pathfinder can do so.
        north = call(c, "walk_to", x=13, y=0, max_steps=120)
        after_north = snapshot(c)
        followup = []
        if after_north["map_id"] == 1:
            followup.append(call(c, "walk_to", x=23, y=25, max_steps=100))
            followup.append(call(c, "heal_at_center", max_steps=80))
        final = snapshot(c)
        return {
            "initial": initial,
            "battle_calls": calls,
            "nickname_frame": nickname,
            "naming": naming,
            "post_capture": post_capture,
            "route_terrain": terrain,
            "north_walk": north,
            "after_north": after_north,
            "followup": followup,
            "final": final,
            "counts": {
                "script_calls": len(c.script_calls),
                "keypresses": len(c.keypresses),
                "oracle_steps": len(c.script_calls) + len(c.keypresses),
            },
            "script_call_log": c.script_calls,
            "keypress_log": c.keypresses,
        }
    finally:
        w._pyboy.stop(False)


def m3_route_samples() -> object:
    """Twenty-five return-path repetitions: five runs at each idle-frame offset."""
    derived = OUT / "states" / "m3_bulbasaur_half_hp.state"
    offsets = (0, 7, 13, 29, 53)
    samples = []
    for idle in offsets:
        for replicate in range(5):
            w, c = start(derived, f"M3-return-{idle}-{replicate}")
            calls = []
            encounters = 0
            try:
                calls.append(call(c, "battle_fight", move="TACKLE"))
                calls.append(call(c, "battle_use_item", item="POKé BALL"))
                if c.read().options == ["YES", "NO"]:
                    naming = ScriptRun(c, budget=2, start_map_id=c.map_id(), start_pos=c.pos())
                    naming.press("down")
                    naming.press("a")
                if c.scene() != "walk":
                    samples.append(
                        {
                            "idle_frames": idle,
                            "replicate": replicate,
                            "status": "capture_not_completed",
                            "calls": calls,
                        }
                    )
                    continue
                w.evolve(idle)
                target_reached = False
                attempts = 0
                while not target_reached and attempts < 8:
                    attempts += 1
                    route = call(c, "walk_to", x=13, y=0, max_steps=120)
                    calls.append(route)
                    if route["code"] == "map_changed" and c.map_id() == 1:
                        target_reached = True
                    elif c.scene().startswith("battle") or route["code"] == "battle_started":
                        encounters += 1
                        flee = call(c, "battle_run")
                        calls.append(flee)
                        if not flee["ok"]:
                            continue
                    else:
                        break
                town = snapshot(c)
                center_calls = []
                if target_reached:
                    center_calls.append(call(c, "walk_to", x=23, y=25, max_steps=100))
                    center_calls.append(call(c, "heal_at_center", max_steps=80))
                samples.append(
                    {
                        "idle_frames": idle,
                        "replicate": replicate,
                        "status": "completed"
                        if center_calls and center_calls[-1]["ok"]
                        else "route_incomplete",
                        "encounters": encounters,
                        "town_after_route": town,
                        "center_calls": center_calls,
                        "calls": calls,
                        "final": snapshot(c),
                        "script_calls": len(c.script_calls),
                        "keypresses": len(c.keypresses),
                        "oracle_steps": len(c.script_calls) + len(c.keypresses),
                    }
                )
            finally:
                w._pyboy.stop(False)
    return samples


def main() -> None:
    data = {"M3_retry": m3(), "M4_full": m4(), "M3_route_samples": m3_route_samples()}
    path = OUT / "continue_m3_m4.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "M3": {
                    "north": data["M3_retry"]["north_walk"]["code"],
                    "map": data["M3_retry"]["after_north"]["map_id"],
                    "final_scene": data["M3_retry"]["final"]["scene"],
                    "steps": data["M3_retry"]["counts"],
                },
                "M3_route_samples": {
                    "n": len(data["M3_route_samples"]),
                    "statuses": {
                        s: sum(x["status"] == s for x in data["M3_route_samples"])
                        for s in {x["status"] for x in data["M3_route_samples"]}
                    },
                },
                "M4": {
                    "pass": data["M4_full"]["predicate_passed"],
                    "steps": data["M4_full"]["counts"],
                    "final": data["M4_full"]["final"],
                },
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
