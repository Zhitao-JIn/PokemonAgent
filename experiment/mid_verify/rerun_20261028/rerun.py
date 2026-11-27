from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))


def _load_project_dependencies() -> tuple[object, ...]:
    from experiment.mid_verify.verify import CountingConsole, snapshot
    from pokemon_agent.world.pyboy_world import PyBoyWorld
    from pokemon_agent.world.ram import W_BATTLE_MON_HP, W_BATTLE_MON_MAX_HP
    from pokemon_agent.world.scripts.engine import ScriptRun

    return (
        CountingConsole,
        snapshot,
        PyBoyWorld,
        W_BATTLE_MON_HP,
        W_BATTLE_MON_MAX_HP,
        ScriptRun,
    )


(
    CountingConsole,
    snapshot,
    PyBoyWorld,
    W_BATTLE_MON_HP,
    W_BATTLE_MON_MAX_HP,
    ScriptRun,
) = _load_project_dependencies()

OUT = Path(__file__).resolve().parent
STATES = ROOT / "evals/agent_goal_run/dataset/v20261028_mid/states"
ROM = ROOT / "assets/rom"
OFFSETS = (0, 7, 13, 29, 53)


def start(file: str, tag: str, idle: int = 0) -> object:
    world = PyBoyWorld(str(ROM), state_path=str(STATES / file), speed=0)
    world.reset(
        task_id=tag, goal="mid verification", success_criteria="task predicate", max_steps=1000
    )
    console = CountingConsole(world)
    if idle:
        world.evolve(idle)
    return world, console


def call(console: object, name: str, **args: str | int) -> dict[str, Any]:
    before = snapshot(console)
    key_start = len(console.keypresses)
    call_start = len(console.script_calls)
    result = console.run_script(name, args)
    observations = [o.model_dump(mode="json") for o in result.observations]
    return {
        "name": name,
        "args": args,
        "code": result.code,
        "ok": result.ok,
        "before": before,
        "after": snapshot(console),
        "data": result.data,
        "observations": observations,
        "calls": result.calls,
        "keys": console.keypresses[key_start:],
        "call_count": len(console.script_calls) - call_start,
        "frames": sum(int(x.get("frames", 0)) for x in result.data.get("steps", [])),
        "settled_false": [x for x in observations if not x.get("settled", True)],
    }


def counts(console: object, manual_keys: int = 0) -> dict[str, int]:
    return {
        "oracle_steps": len(console.script_calls) + manual_keys,
        "internal_keys": len(console.keypresses),
        "script_calls": len(console.script_calls),
    }


def m1_one(idle: int, rep: int) -> dict[str, Any]:
    world, c = start("knowledge_pokemon_center_enter.state", f"M1-{idle}-{rep}", idle)
    encounters: list[dict[str, Any]] = []
    manual_keys = 0
    try:

        def route(x: int, y: int) -> dict[str, Any]:
            nonlocal manual_keys
            attempts = []
            for _ in range(30):
                r = call(c, "walk_to", x=x, y=y, max_steps=250)
                attempts.append(r)
                if r["code"] != "battle_started":
                    if r["code"] in ("ok", "map_changed"):
                        return {"ok": r["ok"], "attempts": attempts}
                    return {"ok": False, "attempts": attempts}
                pos = r["data"].get("pos", r["after"])
                encounter = {"map_id": pos.get("map_id"), "x": pos.get("x"), "y": pos.get("y")}
                encounters.append(encounter)
                intro = 0
                while c.scene() != "battle_menu" and intro < 50:
                    s = ScriptRun(c, budget=1, start_map_id=c.map_id(), start_pos=c.pos())
                    s.press("a")
                    manual_keys += 1
                    intro += 1
                if c.scene() != "battle_menu":
                    return {"ok": False, "failure": "battle_menu_not_reached", "attempts": attempts}
                flee = call(c, "battle_run")
                wait = call(c, "wait_until_scene", scene="walk", timeout_s=10)
                encounter.update(flee=flee["code"], wait=wait["code"])
                if not flee["ok"] or not wait["ok"]:
                    return {"ok": False, "failure": "battle_escape_failed", "attempts": attempts}
            return {"ok": False, "failure": "battle_retry_limit", "attempts": attempts}

        stages = []
        for label, x, y, expected in [
            ("viridian_to_route1", 21, 36, 12),
            ("route1_north", 15, 20, 12),
            ("route1_mid", 15, 26, 12),
            ("route1_south", 11, 26, 12),
            ("pallet", 13, 33, 0),
            ("oak_lab", 12, 11, 40),
        ]:
            result = route(x, y)
            stages.append({"name": label, "result": result, "position": c.pos().model_dump()})
            if not result["ok"] or c.map_id() != expected:
                return {
                    "idle_frames": idle,
                    "replicate": rep,
                    "completed": False,
                    "failure": label,
                    "stages": stages,
                    "encounters": encounters,
                    **counts(c, manual_keys),
                    "manual_keys": manual_keys,
                }
        return {
            "idle_frames": idle,
            "replicate": rep,
            "completed": True,
            "stages": stages,
            "encounters": encounters,
            "encounter_count": len(encounters),
            **counts(c, manual_keys),
            "manual_keys": manual_keys,
            "total_sim_frames": sum(x.get("frames", 0) for x in c.script_calls),
        }
    finally:
        world._pyboy.stop(False)


def run_simple(
    file: str, tag: str, actions: list[tuple[str, dict[str, Any]]], initial_check: object = None
) -> object:
    world, c = start(file, tag)
    try:
        initial = snapshot(c)
        if initial_check:
            initial_check(c)
        records = [call(c, name, **args) for name, args in actions]
        return {"initial": initial, "calls": records, "final": snapshot(c), **counts(c)}
    finally:
        world._pyboy.stop(False)


def m3_capture_sample(idle: int, rep: int) -> dict[str, Any]:
    world, c = start("m3_bulbasaur_half_hp_battle.state", f"M3-capture-{idle}-{rep}", idle)
    try:
        initial = snapshot(c)
        fight = call(c, "battle_fight", move="TACKLE")
        ball = call(c, "battle_use_item", item="POKé BALL")
        nickname = snapshot(c)
        naming = None
        if nickname["options"] == ["YES", "NO"]:
            run = ScriptRun(c, budget=2, start_map_id=c.map_id(), start_pos=c.pos())
            run.press("down")
            run.press("a")
            naming = [o.model_dump(mode="json") for o in run.observations]
        result = {
            "idle_frames": idle,
            "replicate": rep,
            "captured": "was caught" in c.read().screen,
            "initial_enemy_hp": initial["enemy_hp"],
            "fight": fight,
            "ball": ball,
            "nickname": nickname,
            "naming_observations": naming,
            "final": snapshot(c),
            "internal_keys": len(c.keypresses),
            "script_calls": len(c.script_calls),
            "settled_false": [],
        }
        result["settled_false"] = [
            o
            for x in c.script_calls
            for o in x.get("observations", [])
            if not o.get("settled", True)
        ]
        return result
    finally:
        world._pyboy.stop(False)


def main() -> None:
    m3_probe_world, m3_probe = start("m3_bulbasaur_half_hp_battle.state", "M3-preflight")
    try:
        probe = snapshot(m3_probe)
        hp = (int(m3_probe.memory[W_BATTLE_MON_HP]) << 8) | int(
            m3_probe.memory[W_BATTLE_MON_HP + 1]
        )
        max_hp = int(m3_probe.memory[W_BATTLE_MON_MAX_HP])
        if hp != 12 or max_hp != 25 or "12/25" not in probe["screen"]:
            raise RuntimeError(
                f"STOP_M3_PREFLIGHT: cached HP={hp}/{max_hp}; screen={probe['screen']!r}"
            )
    finally:
        m3_probe_world._pyboy.stop(False)

    results: dict[str, Any] = {"m3_start_screen": probe["screen"], "m3_cached_hp": [hp, max_hp]}
    # Full oracle actions mirror the previous verification scripts; additional manual keys are
    # captured below.
    results["M2"] = run_simple(
        "m2_bulbasaur_half_hp.state",
        "M2-full",
        [
            ("walk_to", {"x": 23, "y": 25, "max_steps": 100}),
            ("heal_at_center", {"max_steps": 80}),
            ("exit_map", {"target_warp": -1}),
            ("walk_to", {"x": 29, "y": 19, "max_steps": 100}),
            ("buy_item", {"item": "POKé BALL", "count": 2}),
            ("shop_quit", {}),
            ("exit_map", {"target_warp": -1}),
            ("walk_to", {"x": 20, "y": 26, "max_steps": 120}),
        ],
    )
    results["M3"] = run_simple(
        "m3_bulbasaur_half_hp_battle.state",
        "M3-full",
        [
            ("battle_fight", {"move": "TACKLE"}),
            ("battle_use_item", {"item": "POKé BALL"}),
        ],
    )
    results["M4"] = run_simple(
        "knowledge_shop_interaction.state",
        "M4-full",
        [
            ("walk_to", {"x": 5, "y": 6, "max_steps": 60}),
            ("face_direction", {"direction": "south"}),
            ("talk_to_adjacent_npc", {"direction": "south"}),
            ("walk_to", {"x": 3, "y": 5, "max_steps": 60}),
            ("walk_to", {"x": 3, "y": 4, "max_steps": 60}),
            ("face_direction", {"direction": "north"}),
            ("talk_to_adjacent_npc", {"direction": "north"}),
            ("exit_map", {"target_warp": -1}),
            ("walk_to", {"x": 23, "y": 25, "max_steps": 100}),
            ("heal_at_center", {"max_steps": 80}),
            ("exit_map", {"target_warp": -1}),
            ("walk_to", {"x": 29, "y": 19, "max_steps": 100}),
            ("buy_item", {"item": "ANTIDOTE", "count": 1}),
            ("shop_quit", {}),
        ],
    )
    results["M5"] = run_simple(
        "m5_pidgey_poisoned.state",
        "M5-full",
        [
            ("walk_to", {"x": 29, "y": 19, "max_steps": 100}),
            ("buy_item", {"item": "ANTIDOTE", "count": 1}),
            ("shop_quit", {}),
            ("exit_map", {"target_warp": -1}),
            ("walk_to", {"x": 20, "y": 26, "max_steps": 120}),
            ("use_item", {"item": "POTION", "target": 2}),
            ("use_item", {"item": "ANTIDOTE", "target": 2}),
        ],
    )
    results["M1_samples"] = [m1_one(offset, rep) for offset in OFFSETS for rep in range(5)]
    results["M3_capture_samples"] = [
        m3_capture_sample(offset, rep) for offset in OFFSETS for rep in range(5)
    ]
    results["M3_return_samples"] = []
    # Return-path sampling starts from the dataset battle state; fight and capture use one ball
    # attempt per sample.
    for offset in OFFSETS:
        for rep in range(5):
            world, c = start(
                "m3_bulbasaur_half_hp_battle.state", f"M3-return-{offset}-{rep}", offset
            )
            try:
                initial = snapshot(c)
                _ = call(c, "battle_use_item", item="POKé BALL")
                if c.read().options == ["YES", "NO"]:
                    run = ScriptRun(c, budget=2, start_map_id=c.map_id(), start_pos=c.pos())
                    run.press("down")
                    run.press("a")
                r = call(c, "walk_to", x=13, y=0, max_steps=120)
                encounter = int(r["code"] == "battle_started")
                if encounter:
                    call(c, "battle_run")
                    r = call(c, "walk_to", x=13, y=0, max_steps=120)
                if c.map_id() == 1:
                    call(c, "walk_to", x=23, y=25, max_steps=100)
                    call(c, "heal_at_center", max_steps=80)
                results["M3_return_samples"].append(
                    {
                        "idle_frames": offset,
                        "replicate": rep,
                        "encounters": encounter,
                        "route_code": r["code"],
                        "completed": c.map_id() == 41,
                        **counts(c),
                        "initial": initial,
                        "final": snapshot(c),
                        "settled_false": [
                            o
                            for x in c.script_calls
                            for o in x.get("observations", [])
                            if not o.get("settled", True)
                        ],
                    }
                )
            finally:
                world._pyboy.stop(False)
    results["M4_customer_positions"] = []
    for offset in OFFSETS:
        world, c = start("knowledge_shop_interaction.state", f"M4-customer-{offset}", offset)
        try:
            results["M4_customer_positions"].append(
                {
                    "idle_frames": offset,
                    "position": c.pos().model_dump(),
                    "sprite_positions": [
                        [int(c.memory[0xD4B0 + i * 0x10 + 6]), int(c.memory[0xD4B0 + i * 0x10 + 4])]
                        for i in range(1, 16)
                    ],
                }
            )
        finally:
            world._pyboy.stop(False)

    (OUT / "raw.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "m3_hp": results["m3_cached_hp"],
                "M2": results["M2"]["oracle_steps"],
                "M3": results["M3"]["oracle_steps"],
                "M4": results["M4"]["oracle_steps"],
                "M5": results["M5"]["oracle_steps"],
                "M1_completed": sum(x["completed"] for x in results["M1_samples"]),
                "M1_encounters": sum(x.get("encounter_count", 0) for x in results["M1_samples"]),
                "capture_rate": sum(x["captured"] for x in results["M3_capture_samples"]),
                "M3_route_completed": sum(x["completed"] for x in results["M3_return_samples"]),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
