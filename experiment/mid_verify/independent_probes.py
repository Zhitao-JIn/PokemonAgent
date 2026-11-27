"""Independent V3 customer probes, V4 poison proof, and V6 oracle probe."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from experiment.mid_verify.verify import CountingConsole, snapshot  # noqa: E402
from pokemon_agent.world.pyboy_world import PyBoyWorld  # noqa: E402
from pokemon_agent.world.ram import PARTY_MON_SIZE, W_PARTY_MON1_HP  # noqa: E402

OUT = ROOT / "experiment" / "mid_verify"
STATES = ROOT / "evals/agent_goal_run/dataset/v20261021_retest5/states"
ROM = ROOT / "assets/rom"


def session(state: Path, tag: str) -> object:
    world = PyBoyWorld(str(ROM), state_path=str(state), speed=0)
    world.reset(
        task_id=tag, goal="verification probe", success_criteria="intent predicate", max_steps=1000
    )
    return world, CountingConsole(world)


def record_call(console: object, name: object, **kwargs: object) -> object:
    before = snapshot(console)
    a, k = len(console.script_calls), len(console.keypresses)
    result = console.run_script(name, kwargs)
    return {
        "name": name,
        "args": kwargs,
        "ok": result.ok,
        "code": result.code,
        "data": result.data,
        "before": before,
        "after": snapshot(console),
        "dialog": [o.dialog_text for o in result.observations if o.dialog_text],
        "observations": [o.model_dump(mode="json") for o in result.observations],
        "calls_including_nested": len(console.script_calls) - a,
        "keypresses": console.keypresses[k:],
    }


def customers() -> object:
    world, c = session(STATES / "knowledge_shop_interaction.state", "V3-customers")
    out = {"start": snapshot(c), "npc_grid": {}}
    try:
        for y in range(0, 8):
            out["npc_grid"][str(y)] = [x for x in range(0, 8) if c.is_npc(x, y)]
        # Observe both known customer locations and the x=5 moving customer through stable
        # adjacency.
        for target, player, direction in [
            ("fixed_customer", (3, 4), "north"),
        ]:
            x, y = player
            move = record_call(c, "walk_to", x=x, y=y, max_steps=40)
            face = record_call(c, "face_direction", direction=direction)
            talk = record_call(c, "talk_to_adjacent_npc", direction=direction)
            out[target] = {"move": move, "face": face, "talk": talk, "end": snapshot(c)}
            # Return to M4 exact start for the other NPC attempt.
            if target == "fixed_customer":
                record_call(c, "walk_to", x=3, y=5, max_steps=40)
        out["counts"] = {
            "script_calls": len(c.script_calls),
            "keypresses": len(c.keypresses),
            "oracle_steps": len(c.script_calls) + len(c.keypresses),
        }
        out["script_call_log"] = c.script_calls
        out["keypress_log"] = c.keypresses
    finally:
        world._pyboy.stop(False)
    world2, c2 = session(STATES / "knowledge_shop_interaction.state", "V3-moving-customer")
    try:
        move2 = record_call(c2, "walk_to", x=5, y=6, max_steps=40)
        seen = {
            "at_player": snapshot(c2),
            "neighbors": {
                d: c2.is_npc(*p)
                for d, p in {
                    "north": (5, 5),
                    "south": (5, 7),
                    "east": (6, 6),
                    "west": (4, 6),
                }.items()
            },
        }
        face2 = record_call(c2, "face_direction", direction="south")
        talk2 = record_call(c2, "talk_to_adjacent_npc", direction="south")
        out["moving_customer_initial"] = {
            "move": move2,
            "seen": seen,
            "face": face2,
            "talk": talk2,
            "end": snapshot(c2),
        }
        out["moving_counts"] = {
            "script_calls": len(c2.script_calls),
            "keypresses": len(c2.keypresses),
            "oracle_steps": len(c2.script_calls) + len(c2.keypresses),
        }
    finally:
        world2._pyboy.stop(False)
    return out


def derive_poison() -> object:
    source = STATES / "knowledge_pokemon_center_enter.state"
    path = OUT / "states" / "m5_pidgey_poison.state"
    path.parent.mkdir(parents=True, exist_ok=True)
    world = PyBoyWorld(str(ROM), speed=0)
    try:
        world.load_state(source.read_bytes())
        address = W_PARTY_MON1_HP + PARTY_MON_SIZE + 3
        old = int(world._pyboy.memory[address])
        world._pyboy.memory[address] = 0x08
        payload = world.save_state()
        path.write_bytes(payload)
        return {
            "path": str(path.relative_to(ROOT)),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "address": f"0x{address:04X}",
            "before": f"0x{old:02X}",
            "after": "0x08",
        }
    finally:
        world._pyboy.stop(False)


def poison_menu(derived: object) -> object:
    world, c = session(ROOT / derived["path"], "V4-poison-menu")
    try:
        out = {"start": snapshot(c)}
        out["open_party"] = record_call(c, "open_menu_to", target="POKéMON")
        # Capture decoded party menu, then close with B as a direct script key.
        out["party_screen"] = c.read().model_dump(mode="json")
        out["party_state"] = snapshot(c)
        from pokemon_agent.world.scripts.engine import ScriptRun

        run = ScriptRun(c, budget=1, start_map_id=c.map_id(), start_pos=c.pos())
        run.press("b")
        out["close"] = {
            "observations": [o.model_dump(mode="json") for o in run.observations],
            "final": snapshot(c),
        }
        out["counts"] = {
            "script_calls": len(c.script_calls),
            "keypresses": len(c.keypresses),
            "oracle_steps": len(c.script_calls) + len(c.keypresses),
        }
        return out
    finally:
        world._pyboy.stop(False)


def derive_m2() -> object:
    source = STATES / "knowledge_pokemon_center_enter.state"
    path = OUT / "states" / "m2_bulbasaur_half_hp.state"
    world = PyBoyWorld(str(ROM), speed=0)
    try:
        world.load_state(source.read_bytes())
        # HP is little-endian: D16C is high byte; the low byte holding 25 is D16D.
        address = W_PARTY_MON1_HP + 1
        old = int(world._pyboy.memory[address])
        world._pyboy.memory[address] = old // 2
        payload = world.save_state()
        path.write_bytes(payload)
        return {
            "path": str(path.relative_to(ROOT)),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "address": f"0x{address:04X}",
            "before": f"0x{old:02X}",
            "after": f"0x{old // 2:02X}",
        }
    finally:
        world._pyboy.stop(False)


def run_m2(derived: object) -> object:
    world, c = session(ROOT / derived["path"], "V6-M2-oracle")
    calls = []
    try:
        initial = snapshot(c)
        calls.append(record_call(c, "walk_to", x=23, y=25, max_steps=60))
        calls.append(record_call(c, "heal_at_center", max_steps=60))
        calls.append(record_call(c, "exit_map", target_warp=-1))
        # walk to the mart entrance and allow the existing map transition.
        calls.append(record_call(c, "walk_to", x=29, y=19, max_steps=100))
        calls.append(record_call(c, "buy_item", item="POKé BALL", count=2))
        # Close the shop with B, using one direct key as a counted decision.
        close = record_call(c, "shop_quit")
        calls.append(record_call(c, "exit_map", target_warp=-1))
        calls.append(record_call(c, "walk_to", x=20, y=26, max_steps=100))
        return {
            "initial": initial,
            "calls": calls,
            "shop_close": close,
            "final": snapshot(c),
            "counts": {
                "script_calls": len(c.script_calls),
                "keypresses": len(c.keypresses),
                "oracle_steps": len(c.script_calls) + len(c.keypresses),
            },
            "script_call_log": c.script_calls,
            "keypress_log": c.keypresses,
        }
    finally:
        world._pyboy.stop(False)


def run_m5(derived: object) -> object:
    world, c = session(ROOT / derived["path"], "V4-M5-poison-oracle")
    calls = []
    try:
        initial = snapshot(c)
        calls.append(record_call(c, "walk_to", x=29, y=19, max_steps=120))
        after_route = snapshot(c)
        calls.append(record_call(c, "buy_item", item="ANTIDOTE", count=1))
        shop_close = record_call(c, "shop_quit")
        calls.append(record_call(c, "exit_map", target_warp=-1))
        calls.append(record_call(c, "walk_to", x=20, y=26, max_steps=100))
        calls.append(record_call(c, "open_menu_to", target="ITEM"))
        calls.append(record_call(c, "bag_use", item="POTION", pokemon="PIDGEY"))
        potion_state = snapshot(c)
        # Bag-use returns to item list; use the antidote next from the same list.
        calls.append(record_call(c, "bag_use", item="ANTIDOTE", pokemon="PIDGEY"))
        final = snapshot(c)
        return {
            "initial": initial,
            "after_route": after_route,
            "shop_close": shop_close,
            "calls": calls,
            "after_potion": potion_state,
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
        world._pyboy.stop(False)


def sample_v5() -> object:
    source = STATES / "knowledge_catch_weaken_target.state"
    derived_path = OUT / "states" / "m3_bulbasaur_half_hp.state"
    w = PyBoyWorld(str(ROM), speed=0)
    try:
        w.load_state(source.read_bytes())
        addr = W_PARTY_MON1_HP + 1
        before = int(w._pyboy.memory[addr])
        after = before // 2
        w._pyboy.memory[addr] = after
        blob = w.save_state()
        derived_path.write_bytes(blob)
        derived = {
            "path": str(derived_path.relative_to(ROOT)),
            "sha256": hashlib.sha256(blob).hexdigest(),
            "address": f"0x{addr:04X}",
            "before": f"0x{before:02X}",
            "after": f"0x{after:02X}",
        }
    finally:
        w._pyboy.stop(False)
    damage = []
    capture = []
    frames = (0, 7, 13, 29, 53)
    for i in range(25):
        f = frames[i % len(frames)]
        w, c = session(ROOT / derived["path"], f"V5-damage-{i}")
        try:
            w.evolve(f)
            before = snapshot(c)
            result = record_call(c, "battle_fight", move="TACKLE")
            after = snapshot(c)
            damage.append(
                {
                    "idle_frames": f,
                    "before": before,
                    "result": result,
                    "after": after,
                    "foe_hp_before": before.get("enemy_hp"),
                    "observations": result["observations"],
                }
            )
        finally:
            w._pyboy.stop(False)
    for i in range(25):
        f = frames[i % len(frames)]
        w, c = session(ROOT / derived["path"], f"V5-capture-{i}")
        try:
            w.evolve(f)
            before = snapshot(c)
            result = record_call(c, "battle_use_item", item="POKé BALL")
            after = snapshot(c)
            capture.append({"idle_frames": f, "before": before, "result": result, "after": after})
        finally:
            w._pyboy.stop(False)
    return {"derived": derived, "damage_samples": damage, "capture_samples": capture}


def m3_oracle(v5: object) -> object:
    w, c = session(ROOT / v5["derived"]["path"], "M3-catch-heal-oracle")
    calls = []
    try:
        start = snapshot(c)
        calls.append(record_call(c, "battle_fight", move="TACKLE"))
        calls.append(record_call(c, "battle_use_item", item="POKé BALL"))
        from pokemon_agent.world.scripts.engine import ScriptRun

        nickname_frame = snapshot(c)
        naming_keys = []
        if nickname_frame["options"] == ["YES", "NO"]:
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
        else:
            naming = {"unexpected_frame": nickname_frame}
        boundary = []
        boundary.append(record_call(c, "exit_map", target_warp=-1))
        at_town = snapshot(c)
        # Use the known center entrance from the verified town route.
        boundary.append(record_call(c, "walk_to", x=23, y=25, max_steps=100))
        boundary.append(record_call(c, "heal_at_center", max_steps=60))
        final = snapshot(c)
        return {
            "start": start,
            "calls": calls,
            "nickname_frame": nickname_frame,
            "naming": naming,
            "town_after_exit": at_town,
            "return_calls": boundary,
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


def main() -> None:
    data = {"V3_customers": customers()}
    derived = derive_poison()
    data["V4_derived"] = derived
    data["V4_menu"] = poison_menu(derived)
    m2derived = derive_m2()
    data["V6_derived"] = m2derived
    data["V6_M2"] = run_m2(m2derived)
    data["V4_M5"] = run_m5(derived)
    data["V5_samples"] = sample_v5()
    data["V5_oracle"] = m3_oracle(data["V5_samples"])
    (OUT / "independent_probes.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "V3": data["V3_customers"]["counts"],
                "V4": {
                    "derived": derived,
                    "party": data["V4_menu"]["party_state"],
                    "oracle": data["V4_M5"]["final"],
                },
                "V5": {
                    "damage_n": len(data["V5_samples"]["damage_samples"]),
                    "capture_n": len(data["V5_samples"]["capture_samples"]),
                    "oracle": data["V5_oracle"]["final"],
                    "oracle_steps": data["V5_oracle"]["counts"],
                },
                "V6": {
                    "derived": m2derived,
                    "counts": data["V6_M2"]["counts"],
                    "final": data["V6_M2"]["final"],
                },
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
