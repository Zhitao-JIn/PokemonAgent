from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))


def _load_project_dependencies() -> tuple[object, ...]:
    from experiment.mid_verify.m1_walk_to_pallet import complete_route
    from experiment.mid_verify.verify import CountingConsole, snapshot
    from pokemon_agent.world.pyboy_world import PRESS_FRAMES, PyBoyWorld
    from pokemon_agent.world.ram import SPRITE_STRIDE, W_SPRITES
    from pokemon_agent.world.scripts.engine import ScriptRun
    from pokemon_agent.world.terrain_sprites import sprite_position

    return (
        complete_route,
        CountingConsole,
        snapshot,
        PRESS_FRAMES,
        PyBoyWorld,
        SPRITE_STRIDE,
        W_SPRITES,
        ScriptRun,
        sprite_position,
    )


(
    complete_route,
    CountingConsole,
    snapshot,
    PRESS_FRAMES,
    PyBoyWorld,
    SPRITE_STRIDE,
    W_SPRITES,
    ScriptRun,
    sprite_position,
) = _load_project_dependencies()

OUT = Path(__file__).resolve().parent
STATES = ROOT / "evals/agent_goal_run/dataset/v20261028_mid/states"
ROM = ROOT / "assets/rom"
OFFSETS = (0, 7, 13, 29, 53)


class MeasuredWorld(PyBoyWorld):
    def __init__(self, *args: object, **kwargs: object) -> None:
        self.tick_frames = 0
        super().__init__(*args, **kwargs)

    def _tick(self, frames: int) -> None:
        self.tick_frames += frames
        super()._tick(frames)


class MeasuredConsole(CountingConsole):
    instances: list[MeasuredConsole] = []

    def __init__(self, world: MeasuredWorld) -> None:
        super().__init__(world)
        self.audit_observations: list[dict[str, Any]] = []
        self.script_timing: list[dict[str, Any]] = []
        self.instances.append(self)

    def frames(self) -> int:
        return self._w.tick_frames + len(self.keypresses) * PRESS_FRAMES

    def run_script(self, name: str, args: dict[str, str | int]) -> object:
        before_frames = self.frames()
        before_keys = len(self.keypresses)
        result = super().run_script(name, args)
        self.script_timing.append(
            {
                "name": name,
                "args": dict(args),
                "frames": self.frames() - before_frames,
                "keypresses": len(self.keypresses) - before_keys,
                "ok": result.ok,
                "code": result.code,
            }
        )
        return result


def install_observation_audit() -> None:
    original = ScriptRun._observe

    def observed(run: ScriptRun, text: object, *, settled: bool) -> None:
        original(run, text, settled=settled)
        run.console.audit_observations.append(run.observations[-1].model_dump(mode="json"))

    ScriptRun._observe = observed


def start(state_name: str, tag: str, idle: int = 0) -> tuple[MeasuredWorld, MeasuredConsole]:
    world = MeasuredWorld(str(ROM), state_path=str(STATES / state_name), speed=0)
    world.reset(
        task_id=tag, goal="mid verification", success_criteria="intent predicate", max_steps=1000
    )
    console = MeasuredConsole(world)
    if idle:
        world.evolve(idle)
    return world, console


def call(console: MeasuredConsole, name: str, **args: str | int) -> dict[str, Any]:
    start_frame = console.frames()
    key_start = len(console.keypresses)
    call_start = len(console.script_calls)
    before = snapshot(console)
    result = console.run_script(name, args)
    return {
        "name": name,
        "args": args,
        "ok": result.ok,
        "code": result.code,
        "data": result.data,
        "before": before,
        "after": snapshot(console),
        "dialog": [o.dialog_text for o in result.observations if o.dialog_text],
        "observations": [o.model_dump(mode="json") for o in result.observations],
        "frames": console.frames() - start_frame,
        "keypresses": len(console.keypresses) - key_start,
        "calls_including_nested": len(console.script_calls) - call_start,
    }


def settled_false(console: MeasuredConsole) -> list[dict[str, Any]]:
    return [o for o in console.audit_observations if not o.get("settled", True)]


def save_partial(results: dict[str, Any]) -> None:
    (OUT / "continuation_raw.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def sample_m1(idle: int, replicate: int) -> dict[str, Any]:
    world, console = start("knowledge_pokemon_center_enter.state", f"M1-{idle}-{replicate}", idle)
    manual = [0]
    try:
        initial = snapshot(console)
        route = complete_route(console, manual, f"{idle}-{replicate}")
        final = snapshot(console)
        encounters = route.get("encounters", [])
        step_count = len(console.script_calls) + manual[0]
        result = {
            "idle_frames": idle,
            "replicate": replicate,
            "completed": route["ok"],
            "failure": route.get("failure"),
            "encounters": encounters,
            "encounter_count": len(encounters),
            "oracle_steps": step_count,
            "internal_keypresses": len(console.keypresses),
            "manual_battle_menu_keys": manual[0],
            "total_sim_frames": console.frames(),
            "start": {k: initial[k] for k in ("map_id", "x", "y")},
            "final": {k: final[k] for k in ("map_id", "x", "y", "scene")},
            "stages": route.get("stages", []),
            "battle_frame_calls": [
                x for x in console.script_timing if x["name"] in {"battle_run", "wait_until_scene"}
            ],
            "settled_false": settled_false(console),
        }
        if not result["completed"]:
            raise RuntimeError(f"STOP_M1_ORACLE: {idle}/{replicate}: {result['failure']}")
        return result
    finally:
        world._pyboy.stop(False)


def oracle_m2() -> dict[str, Any]:
    world, console = start("m2_bulbasaur_half_hp.state", "M2-full")
    try:
        initial = snapshot(console)
        actions = [
            ("walk_to", {"x": 23, "y": 25, "max_steps": 60}),
            ("heal_at_center", {"max_steps": 60}),
            ("exit_map", {"target_warp": -1}),
            ("walk_to", {"x": 29, "y": 19, "max_steps": 100}),
            ("buy_item", {"item": "POKé BALL", "count": 2}),
            ("shop_quit", {}),
            ("exit_map", {"target_warp": -1}),
            ("walk_to", {"x": 20, "y": 26, "max_steps": 100}),
        ]
        records = []
        boundaries = {}
        for index, (name, args) in enumerate(actions):
            records.append(call(console, name, **args))
            if not records[-1]["ok"] and not (
                name == "walk_to" and records[-1]["code"] == "map_changed"
            ):
                raise RuntimeError(f"STOP_M2_ORACLE: {name} returned {records[-1]['code']}")
            if index == 1:
                boundaries["healed"] = len(console.script_calls) + len(console.keypresses)
            elif index == 4:
                boundaries["purchase"] = len(console.script_calls) + len(console.keypresses)
            elif index == 7:
                boundaries["returned"] = len(console.script_calls) + len(console.keypresses)
        final = snapshot(console)
        map_sequence = [initial["map_id"], *[x["after"]["map_id"] for x in records]]
        return {
            "initial": initial,
            "calls": records,
            "final": final,
            "boundaries": boundaries,
            "oracle_steps": len(console.script_calls) + len(console.keypresses),
            "internal_keypresses": len(console.keypresses),
            "map_changes": sum(
                a != b for a, b in zip(map_sequence, map_sequence[1:], strict=False)
            ),
            "settled_false": settled_false(console),
            "treatment_frames": sum(x["frames"] for x in records[:2]),
        }
    finally:
        world._pyboy.stop(False)


def tackle_sample(idle: int, replicate: int) -> dict[str, Any]:
    world, console = start(
        "m3_bulbasaur_half_hp_battle.state", f"M3-sample-{idle}-{replicate}", idle
    )
    try:
        before = snapshot(console)
        fight = call(console, "battle_fight", move="TACKLE")
        after = fight["after"]
        if not fight["ok"]:
            raise RuntimeError(f"STOP_M3_TACKLE_SAMPLE: {idle}/{replicate}: {fight['code']}")
        return {
            "idle_frames": idle,
            "replicate": replicate,
            "enemy_hp_before_after": [before["enemy_hp"], after["enemy_hp"]],
            "party_hp_before_after": [before["party"][0]["hp"], after["party"][0]["hp"]],
            "battle_call_frames": fight["frames"],
            "settled_false": settled_false(console),
        }
    finally:
        world._pyboy.stop(False)


def capture_sample(idle: int, replicate: int) -> dict[str, Any]:
    world, console = start(
        "m3_bulbasaur_half_hp_battle.state", f"M3-capture-{idle}-{replicate}", idle
    )
    try:
        before = snapshot(console)
        ball = call(console, "battle_use_item", item="POKé BALL")
        screen_caught = any(
            "was caught" in o.get("screen", "").lower() for o in ball["observations"]
        )
        nickname = ball["after"]["options"] == ["YES", "NO"]
        return {
            "idle_frames": idle,
            "replicate": replicate,
            "enemy_hp_before": before["enemy_hp"],
            "captured": screen_caught or nickname,
            "nickname_prompt": nickname,
            "capture_result": ball["data"].get("summary", ""),
            "battle_call_frames": ball["frames"],
            "settled_false": settled_false(console),
        }
    finally:
        world._pyboy.stop(False)


def oracle_m3() -> dict[str, Any]:
    world, console = start("m3_bulbasaur_half_hp_battle.state", "M3-full")
    try:
        initial = snapshot(console)
        battle_frames = 0
        fight = call(console, "battle_fight", move="TACKLE")
        battle_frames += fight["frames"]
        if not fight["ok"]:
            raise RuntimeError(f"STOP_M3_ORACLE: Tackle failed: {fight['code']}")
        ball = call(console, "battle_use_item", item="POKé BALL")
        battle_frames += ball["frames"]
        if ball["after"]["options"] != ["YES", "NO"]:
            raise RuntimeError(f"STOP_M3_ORACLE: no nickname prompt after ball: {ball['data']}")
        naming = ScriptRun(
            console, budget=2, start_map_id=console.map_id(), start_pos=console.pos()
        )
        naming.press("down")
        naming.press("a")
        nickname_observations = [x.model_dump(mode="json") for x in naming.observations]
        battle_frames += 2 * PRESS_FRAMES
        route = call(console, "walk_to", x=13, y=0, max_steps=120)
        if route["code"] == "battle_started":
            raise RuntimeError("STOP_M3_ORACLE: random encounter on required oracle route")
        if route["code"] != "map_changed" or console.map_id() != 1:
            raise RuntimeError(f"STOP_M3_ORACLE: route home failed: {route['code']}")
        town = snapshot(console)
        center_walk = call(console, "walk_to", x=23, y=25, max_steps=100)
        heal = call(console, "heal_at_center", max_steps=80)
        if not (center_walk["ok"] or center_walk["code"] == "map_changed") or not heal["ok"]:
            raise RuntimeError("STOP_M3_ORACLE: center treatment failed")
        map_sequence = [
            initial["map_id"],
            fight["after"]["map_id"],
            ball["after"]["map_id"],
            route["after"]["map_id"],
            center_walk["after"]["map_id"],
            heal["after"]["map_id"],
        ]
        return {
            "initial": initial,
            "fight": fight,
            "ball": ball,
            "nickname_observations": nickname_observations,
            "town_after_route": town,
            "route": route,
            "center_walk": center_walk,
            "heal": heal,
            "final": snapshot(console),
            "oracle_steps": len(console.script_calls) + len(console.keypresses),
            "internal_keypresses": len(console.keypresses),
            "map_changes": sum(
                a != b for a, b in zip(map_sequence, map_sequence[1:], strict=False)
            ),
            "battle_frames": battle_frames,
            "heal_frames": center_walk["frames"] + heal["frames"],
            "settled_false": settled_false(console),
        }
    finally:
        world._pyboy.stop(False)


def route_sample(idle: int, replicate: int) -> dict[str, Any]:
    world, console = start("m3_bulbasaur_half_hp_battle.state", f"M3-return-{idle}-{replicate}")
    try:
        fight = call(console, "battle_fight", move="TACKLE")
        ball = call(console, "battle_use_item", item="POKé BALL")
        if ball["after"]["options"] != ["YES", "NO"]:
            return {
                "idle_frames": idle,
                "replicate": replicate,
                "status": "capture_failed",
                "encounters": [],
                "encounter_count": 0,
                "oracle_steps": len(console.script_calls) + len(console.keypresses),
                "internal_keypresses": len(console.keypresses),
                "settled_false": settled_false(console),
            }
        naming = ScriptRun(
            console, budget=2, start_map_id=console.map_id(), start_pos=console.pos()
        )
        naming.press("down")
        naming.press("a")
        world.evolve(idle)
        encounters = []
        route_attempts = 0
        while route_attempts < 10:
            route_attempts += 1
            r = call(console, "walk_to", x=13, y=0, max_steps=120)
            if r["code"] == "map_changed" and console.map_id() == 1:
                break
            if r["code"] != "battle_started":
                raise RuntimeError(
                    f"STOP_M3_RETURN: route failed at {idle}/{replicate}: {r['code']}"
                )
            encounter = r["data"].get("pos", console.pos().model_dump())
            encounters.append(encounter)
            flee = call(console, "battle_run")
            if not flee["ok"]:
                raise RuntimeError(f"STOP_M3_RETURN: escape failed at {idle}/{replicate}")
        else:
            raise RuntimeError(f"STOP_M3_RETURN: route retry limit at {idle}/{replicate}")
        center_walk = call(console, "walk_to", x=23, y=25, max_steps=100)
        heal = call(console, "heal_at_center", max_steps=80)
        if not (center_walk["ok"] or center_walk["code"] == "map_changed") or not heal["ok"]:
            raise RuntimeError(f"STOP_M3_RETURN: treatment failed at {idle}/{replicate}")
        return {
            "idle_frames": idle,
            "replicate": replicate,
            "status": "completed",
            "encounters": encounters,
            "encounter_count": len(encounters),
            "oracle_steps": len(console.script_calls) + len(console.keypresses),
            "internal_keypresses": len(console.keypresses),
            "completed": all(m["hp"] == m["max_hp"] for m in snapshot(console)["party"]),
            "battle_frames": fight["frames"] + ball["frames"],
            "treatment_frames": center_walk["frames"] + heal["frames"],
            "settled_false": settled_false(console),
        }
    finally:
        world._pyboy.stop(False)


def m4_moving_positions() -> list[dict[str, Any]]:
    result = []
    for idle in OFFSETS:
        world, console = start("knowledge_shop_interaction.state", f"M4-customer-{idle}", idle)
        try:
            slots = []
            for slot in range(1, 16):
                picture = int(console.memory[W_SPRITES + slot * SPRITE_STRIDE])
                if picture == 4:
                    slots.append(
                        {
                            "slot": slot,
                            "picture_id": picture,
                            "xy": sprite_position(console.memory, slot),
                        }
                    )
            result.append(
                {
                    "idle_frames": idle,
                    "moving_customer": slots,
                    "player": console.pos().model_dump(),
                }
            )
        finally:
            world._pyboy.stop(False)
    return result


def oracle_m4() -> dict[str, Any]:
    from experiment.mid_verify import continue_m3_m4 as prior

    prior.STATES = STATES
    prior.PyBoyWorld = MeasuredWorld
    prior.CountingConsole = MeasuredConsole
    return prior.m4(include_clerk_check=True)


def oracle_m5() -> dict[str, Any]:
    world, console = start("m5_pidgey_poisoned.state", "M5-full")
    try:
        initial = snapshot(console)
        calls = [
            call(console, "walk_to", x=29, y=19, max_steps=120),
            call(console, "buy_item", item="ANTIDOTE", count=1),
            call(console, "shop_quit"),
            call(console, "exit_map", target_warp=-1),
            call(console, "walk_to", x=20, y=26, max_steps=100),
            call(console, "open_menu_to", target="ITEM"),
            call(console, "bag_use", item="POTION", pokemon="PIDGEY"),
        ]
        after_potion = snapshot(console)
        calls.append(call(console, "bag_use", item="ANTIDOTE", pokemon="PIDGEY"))
        final = snapshot(console)
        failed_calls = [
            x["name"]
            for x in calls
            if not x["ok"] and not (x["name"] == "walk_to" and x["code"] == "map_changed")
        ]
        if failed_calls:
            raise RuntimeError(f"STOP_M5_ORACLE: failing call {failed_calls}")
        return {
            "initial": initial,
            "calls": calls,
            "after_potion": after_potion,
            "final": final,
            "map_ids": [initial["map_id"], *[x["after"]["map_id"] for x in calls]],
            "oracle_steps": len(console.script_calls) + len(console.keypresses),
            "internal_keypresses": len(console.keypresses),
            "settled_false": settled_false(console),
        }
    finally:
        world._pyboy.stop(False)


def main() -> None:
    install_observation_audit()
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    checkpoint = OUT / "continuation_raw.json"
    results: dict[str, Any] = (
        json.loads(checkpoint.read_text(encoding="utf-8"))
        if args.resume and checkpoint.exists()
        else {}
    )
    # M3 screen preflight is a hard stop and precedes every oracle.
    probe_world, probe = start("m3_bulbasaur_half_hp_battle.state", "M3-screen-check")
    try:
        screen = probe.read().screen
        if "12/ 25" not in screen:
            raise RuntimeError(f"STOP_M3_PREFLIGHT: expected screen HP 12/25, got {screen!r}")
        results["M3_preflight_screen_hp"] = [
            line.strip() for line in screen.splitlines() if "/ 25" in line
        ]
    finally:
        probe_world._pyboy.stop(False)

    if "M1_samples" not in results:
        results["M1_samples"] = []
        for idle in OFFSETS:
            for replicate in range(5):
                results["M1_samples"].append(sample_m1(idle, replicate))
                save_partial(results)
        m1_steps = [s["oracle_steps"] for s in results["M1_samples"]]
        results["M1_summary"] = {
            "n": 25,
            "completed": sum(s["completed"] for s in results["M1_samples"]),
            "encounter_rate": sum(s["encounter_count"] > 0 for s in results["M1_samples"]) / 25,
            "encounter_count": sum(s["encounter_count"] for s in results["M1_samples"]),
            "steps_min_median_max": [min(m1_steps), statistics.median(m1_steps), max(m1_steps)],
            "idle_groups": {
                str(o): {
                    "encounters": sum(
                        s["encounter_count"] for s in results["M1_samples"] if s["idle_frames"] == o
                    ),
                    "steps": [
                        s["oracle_steps"] for s in results["M1_samples"] if s["idle_frames"] == o
                    ],
                }
                for o in OFFSETS
            },
        }
        save_partial(results)

    if "M2" not in results:
        results["M2"] = oracle_m2()
        save_partial(results)
    if "M3" not in results:
        results["M3"] = oracle_m3()
        save_partial(results)
    results.setdefault("M3_tackle_samples", [])
    while len(results["M3_tackle_samples"]) < 25:
        offset = OFFSETS[len(results["M3_tackle_samples"]) // 5]
        replicate = len(results["M3_tackle_samples"]) % 5
        results["M3_tackle_samples"].append(tackle_sample(offset, replicate))
        save_partial(results)
    results.setdefault("M3_capture_samples", [])
    while len(results["M3_capture_samples"]) < 25:
        offset = OFFSETS[len(results["M3_capture_samples"]) // 5]
        replicate = len(results["M3_capture_samples"]) % 5
        results["M3_capture_samples"].append(capture_sample(offset, replicate))
        save_partial(results)
    results.setdefault("M3_return_samples", [])
    while len(results["M3_return_samples"]) < 25:
        offset = OFFSETS[len(results["M3_return_samples"]) // 5]
        replicate = len(results["M3_return_samples"]) % 5
        results["M3_return_samples"].append(route_sample(offset, replicate))
        save_partial(results)
    save_partial(results)
    if "M4" not in results:
        results["M4"] = oracle_m4()
        m4_console = MeasuredConsole.instances[-1]
        results["M4"]["treatment_frames"] = sum(
            item["frames"]
            for item in m4_console.script_timing
            if item["name"] == "heal_at_center"
            or (
                item["name"] == "walk_to"
                and item["args"].get("x") == 23
                and item["args"].get("y") == 25
            )
        )
        results["M4"]["settled_false_all"] = settled_false(m4_console)
        save_partial(results)
    if not results["M4"].get("predicate_passed", False):
        save_partial(results)
        raise RuntimeError(
            "STOP_M4_ORACLE: task predicate failed; skip customer probes and every later task"
        )
    if "M4_moving_customer_positions" not in results:
        results["M4_moving_customer_positions"] = m4_moving_positions()
        save_partial(results)
    if "M5" not in results:
        results["M5"] = oracle_m5()
        if results["M5"]["final"]["party"][1]["status"] != "ok":
            save_partial(results)
            raise RuntimeError("STOP_M5_ORACLE: Pidgey status did not clear")
    results["settled_false"] = {
        "M1": [o for s in results["M1_samples"] for o in s["settled_false"]],
        "M2": results["M2"]["settled_false"],
        "M3": results["M3"]["settled_false"],
        "M3_tackle_samples": [o for s in results["M3_tackle_samples"] for o in s["settled_false"]],
        "M3_capture_samples": [
            o for s in results["M3_capture_samples"] for o in s["settled_false"]
        ],
        "M3_return_samples": [o for s in results["M3_return_samples"] for o in s["settled_false"]],
        "M4": results["M4"]["settled_false_all"],
        "M5": results["M5"]["settled_false"],
    }
    results["settled_false_total"] = sum(len(group) for group in results["settled_false"].values())
    (OUT / "continuation_raw.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(
        json.dumps(
            {
                "M1": results["M1_summary"],
                "M2": {
                    k: results["M2"][k]
                    for k in ("oracle_steps", "internal_keypresses", "boundaries")
                },
                "M3": {
                    k: results["M3"][k]
                    for k in (
                        "oracle_steps",
                        "internal_keypresses",
                        "map_changes",
                        "battle_frames",
                        "heal_frames",
                    )
                },
                "M3_captures": {
                    str(o): sum(
                        s["captured"]
                        for s in results["M3_capture_samples"]
                        if s["idle_frames"] == o
                    )
                    for o in OFFSETS
                },
                "M3_returns": {
                    str(o): {
                        "encounters": sum(
                            s["encounter_count"]
                            for s in results["M3_return_samples"]
                            if s["idle_frames"] == o
                        ),
                        "steps": [
                            s["oracle_steps"]
                            for s in results["M3_return_samples"]
                            if s["idle_frames"] == o
                        ],
                    }
                    for o in OFFSETS
                },
                "M4": {
                    "predicate_passed": results["M4"]["predicate_passed"],
                    "counts": results["M4"]["counts"],
                    "lines": results["M4"]["transcript"],
                },
                "M5": {
                    k: results["M5"][k] for k in ("oracle_steps", "internal_keypresses", "map_ids")
                },
                "settled_false_total": results["settled_false_total"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
