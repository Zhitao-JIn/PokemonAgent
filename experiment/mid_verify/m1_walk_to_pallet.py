"""One-off simulator verification for replacement M1, no production changes."""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def _load_project_dependencies() -> tuple[object, ...]:
    from experiment.mid_verify.verify import CountingConsole, snapshot
    from pokemon_agent.world.pyboy_world import PyBoyWorld
    from pokemon_agent.world.ram import W_NUM_WARPS, _entries
    from pokemon_agent.world.scripts.engine import ScriptRun

    return (
        CountingConsole,
        snapshot,
        PyBoyWorld,
        W_NUM_WARPS,
        _entries,
        ScriptRun,
    )


(
    CountingConsole,
    snapshot,
    PyBoyWorld,
    W_NUM_WARPS,
    _entries,
    ScriptRun,
) = _load_project_dependencies()

ROM = ROOT / "assets" / "rom"
STATE = (
    ROOT
    / "evals"
    / "agent_goal_run"
    / "dataset"
    / "v20261021_retest5"
    / "states"
    / "knowledge_pokemon_center_enter.state"
)
OUT = ROOT / "experiment" / "mid_verify"


def begin(tag: object, idle: object = 0) -> object:
    w = PyBoyWorld(str(ROM), state_path=str(STATE), speed=0)
    w.reset(task_id=tag, goal="mid_walk_to_pallet", success_criteria="map 40", max_steps=1000)
    c = CountingConsole(w)
    if idle:
        w.evolve(idle)
    return w, c


def call(c: object, name: object, **args: object) -> object:
    r = c.run_script(name, args)
    return r


def decision_count(c: object, manual: object) -> object:
    return len(c.script_calls) + manual


def flee_battle(c: object, encounters: object, manual_ref: object) -> object:
    start_key = len(c.keypresses)
    intro_keys = 0
    while c.scene() != "battle_menu" and intro_keys < 40:
        s = ScriptRun(c, budget=1, start_map_id=c.map_id(), start_pos=c.pos())
        s.press("a")
        intro_keys += 1
        manual_ref[0] += 1
    if c.scene() != "battle_menu":
        return {"status": "battle_menu_not_reached", "intro_keys": intro_keys}
    attempts = []
    for _ in range(8):
        r = call(c, "battle_run")
        attempts.append({"ok": r.ok, "code": r.code, "summary": r.data.get("summary", "")})
        if r.ok and r.code == "ok":
            break
    if not attempts or not (attempts[-1]["ok"] and attempts[-1]["code"] == "ok"):
        return {"status": "escape_not_completed", "intro_keys": intro_keys, "attempts": attempts}
    wait = call(c, "wait_until_scene", scene="walk", timeout_s=10)
    encounter = encounters[-1]
    encounter.update(
        {
            "intro_keys": intro_keys,
            "escape_attempts": attempts,
            "escape_wait_code": wait.code,
            "escape_script_calls": len(c.script_calls),
            "escape_key_count": len(c.keypresses) - start_key,
        }
    )
    return {
        "status": "escaped" if wait.ok else "return_to_walk_failed",
        "intro_keys": intro_keys,
        "attempts": attempts,
        "wait": wait.code,
    }


def route_to(
    c: object, x: object, y: object, encounters: object, manual_ref: object, tag: object
) -> object:
    records = []
    for _ in range(20):
        before = c.pos().model_dump()
        r = call(c, "walk_to", x=x, y=y, max_steps=200)
        after = c.pos().model_dump()
        records.append(
            {
                "name": "walk_to",
                "target": [x, y],
                "code": r.code,
                "before": before,
                "after": after,
                "steps_used": r.data.get("steps_used"),
            }
        )
        if r.code == "battle_started":
            pos = r.data.get("pos", after)
            encounters.append(
                {
                    "index": len(encounters) + 1,
                    "map_id": pos.get("map_id"),
                    "x": pos.get("x"),
                    "y": pos.get("y"),
                    "route_target": [x, y],
                }
            )
            resolved = flee_battle(c, encounters, manual_ref)
            records.append({"battle_resolution": resolved})
            if resolved["status"] != "escaped":
                return {"ok": False, "records": records, "failure": resolved}
            continue
        if r.code in ("ok", "map_changed"):
            return {"ok": True, "records": records}
        return {"ok": False, "records": records, "failure": {"code": r.code, "data": r.data}}
    return {"ok": False, "records": records, "failure": "retry_limit"}


def complete_route(c: object, manual_ref: object, tag: object) -> object:
    stages = []
    encounters = []
    boundaries = {}

    def stage(name: object, fn: object) -> object:
        before_step = decision_count(c, manual_ref[0])
        before_keys = len(c.keypresses)
        result = fn()
        after_step = decision_count(c, manual_ref[0])
        after_keys = len(c.keypresses)
        stages.append(
            {
                "name": name,
                "start_step": before_step + 1,
                "end_step": after_step,
                "oracle_steps": after_step - before_step,
                "physical_keys": after_keys - before_keys,
                "result": result,
                "position": c.pos().model_dump(),
            }
        )
        return result

    a = stage("Viridian city to Route 1", lambda: route_to(c, 21, 36, encounters, manual_ref, tag))
    if not a["ok"] or c.map_id() != 12:
        return {
            "ok": False,
            "failure": "viridian_to_route1",
            "stages": stages,
            "encounters": encounters,
            "boundaries": boundaries,
        }
    boundaries["leave_viridian"] = {
        "step": decision_count(c, manual_ref[0]),
        "position": c.pos().model_dump(),
    }
    points = [(15, 20), (15, 26), (11, 26), (13, 33)]
    for index, point in enumerate(points):
        a = stage(
            f"Route 1 waypoint {point}",
            lambda point=point: route_to(c, *point, encounters, manual_ref, tag),
        )
        expected_map = 12 if index < len(points) - 1 else 0
        if not a["ok"] or c.map_id() != expected_map:
            return {
                "ok": False,
                "failure": f"route1_waypoint_{point}",
                "stages": stages,
                "encounters": encounters,
                "boundaries": boundaries,
            }
    boundaries["arrive_pallet"] = {
        "step": decision_count(c, manual_ref[0]),
        "position": c.pos().model_dump(),
    }
    a = stage("Pallet Town to Oak Lab", lambda: route_to(c, 12, 11, encounters, manual_ref, tag))
    if not a["ok"] or c.map_id() != 40:
        return {
            "ok": False,
            "failure": "pallet_to_lab",
            "stages": stages,
            "encounters": encounters,
            "boundaries": boundaries,
        }
    boundaries["enter_lab"] = {
        "step": decision_count(c, manual_ref[0]),
        "position": c.pos().model_dump(),
    }
    return {"ok": True, "stages": stages, "encounters": encounters, "boundaries": boundaries}


def exit_south(c: object, encounters: object, manual_ref: object, tag: object) -> object:
    records = []
    for _ in range(20):
        before = c.pos().model_dump()
        r = call(c, "exit_map", target_warp=1)
        after = c.pos().model_dump()
        records.append(
            {
                "name": "exit_map",
                "code": r.code,
                "before": before,
                "after": after,
                "dir": r.data.get("dir"),
            }
        )
        if r.code == "battle_started":
            pos = r.data.get("pos", after)
            encounters.append(
                {
                    "index": len(encounters) + 1,
                    "map_id": pos.get("map_id"),
                    "x": pos.get("x"),
                    "y": pos.get("y"),
                    "route_target": "south_exit",
                }
            )
            q = flee_battle(c, encounters, manual_ref)
            records.append({"battle_resolution": q})
            if q["status"] != "escaped":
                return {"ok": False, "records": records, "failure": q}
            continue
        return {"ok": r.ok and r.code == "ok", "records": records, "code": r.code, "pos": after}
    return {"ok": False, "records": records, "failure": "retry_limit"}


def one_sample(idle: object, rep: object) -> object:
    w, c = begin(f"M1-walk-{idle}-{rep}", idle)
    manual = [0]
    try:
        initial = snapshot(c)
        result = complete_route(c, manual, f"{idle}-{rep}")
        final = snapshot(c)
        return {
            "idle_frames": idle,
            "replicate": rep,
            "completed": result["ok"],
            "failure": result.get("failure"),
            "stages": result.get("stages", []),
            "boundaries": result.get("boundaries", {}),
            "encounters": result.get("encounters", []),
            "oracle_steps": decision_count(c, manual[0]),
            "script_calls": len(c.script_calls),
            "direct_single_key_steps": manual[0],
            "keypress_count": len(c.keypresses),
            "keypress_log": c.keypresses,
            "start_party": initial["party"],
            "end_party": final["party"],
            "party_hp_delta": [
                {
                    "species_id": a["species_id"],
                    "delta": b["hp"] - a["hp"],
                    "start_hp": a["hp"],
                    "end_hp": b["hp"],
                }
                for a, b in zip(initial["party"], final["party"], strict=False)
            ],
            "start": {
                "map_id": initial["map_id"],
                "x": initial["x"],
                "y": initial["y"],
                "bag": initial["bag"],
                "money": initial["money"],
            },
            "final": {
                "map_id": final["map_id"],
                "x": final["x"],
                "y": final["y"],
                "scene": final["scene"],
            },
        }
    finally:
        w._pyboy.stop(False)


def main() -> None:
    samples = [one_sample(idle, rep) for idle in (0, 7, 13, 29, 53) for rep in range(5)]
    completed = [s for s in samples if s["completed"]]
    steps = [s["oracle_steps"] for s in completed]
    summary = {
        "n": len(samples),
        "completed": len(completed),
        "failed": len(samples) - len(completed),
        "encounter_trials": sum(bool(s["encounters"]) for s in samples),
        "encounter_count": sum(len(s["encounters"]) for s in samples),
        "encounter_rate": sum(bool(s["encounters"]) for s in samples) / len(samples),
        "steps_min_median_max": [min(steps), statistics.median(steps), max(steps)]
        if steps
        else None,
        "offsets": {
            str(o): {
                "n": sum(s["idle_frames"] == o for s in samples),
                "encounters": sum(len(s["encounters"]) for s in samples if s["idle_frames"] == o),
                "completed": sum(s["completed"] for s in samples if s["idle_frames"] == o),
            }
            for o in (0, 7, 13, 29, 53)
        },
    }
    output = {"samples": samples, "summary": summary}
    target = OUT / "m1_walk_to_pallet_samples.json"
    target.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def main_probe() -> object:
    w, c = begin("M1-map-facts", 0)
    manual = [0]
    try:
        res = complete_route(c, manual, "probe")
        facts = {
            "completed": res["ok"],
            "failure": res.get("failure"),
            "boundaries": res.get("boundaries"),
            "position": c.pos().model_dump(),
            "warp_count": int(c.memory[W_NUM_WARPS]),
            "warp_rows_y_x_destwarp_destmap": _entries(c.memory, W_NUM_WARPS, 4),
            "terrain": c.terrain().model_dump(mode="json"),
            "route": res,
        }
        (OUT / "m1_walk_to_pallet_probe.json").write_text(
            json.dumps(facts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(
            json.dumps(
                {k: v for k, v in facts.items() if k != "route"}, ensure_ascii=True, indent=2
            )
        )
    finally:
        w._pyboy.stop(False)


if __name__ == "__main__":
    main()
