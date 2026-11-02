from __future__ import annotations

from pathlib import Path
from typing import Any

from pokemon_agent.world.pyboy_world import PyBoyWorld
from pokemon_agent.world.scene import W_IS_IN_BATTLE
from pokemon_agent.world.scripts.engine import ScriptResult
from pokemon_agent.world.scripts.scenes.battle import battle_view

from .runner import (
    OracleConsole,
    OracleLedger,
    OracleResult,
    finish,
    mark,
    new_ledger,
    snapshot,
    world_session,
)

MILESTONE_NAMES = (
    "bedroom_start",
    "downstairs_map_37",
    "pallet_town_outside",
    "oak_intercepts_on_route_1_approach",
    "oak_leads_to_lab",
    "blue_and_oak_lab_dialogue",
    "starter_choice_available",
    "bulbasaur_selected_no_nickname",
    "mandatory_rival_battle_start",
    "mandatory_rival_battle_complete",
    "lab_exit_to_pallet",
    "route_1_entry",
    "viridian_city_arrival",
)


def _call(console: OracleConsole, script: str, **args: str | int) -> ScriptResult:
    return console.run_script(script, args)


def _press(console: OracleConsole, key: str, frames: int = 60) -> None:
    console.press(key)
    console.tick(frames)


def _required(console: OracleConsole, script: str, **args: str | int) -> ScriptResult:
    result = _call(console, script, **args)
    if not result.ok and result.code not in {"map_changed", "battle_started"}:
        raise RuntimeError(f"long route {script} failed: {result.code} {result.data}")
    return result


def run(
    world_or_state: OracleConsole | PyBoyWorld | str | Path | bytes, *, idle_frames: int = 0
) -> OracleResult:
    if not isinstance(world_or_state, OracleConsole):
        with world_session(world_or_state, task_id="long-route") as started:
            return run(started, idle_frames=idle_frames)
    console = world_or_state
    ledger = new_ledger(console)
    if idle_frames:
        console.world.evolve(idle_frames)
        console.frames += idle_frames
    _run_route(console, ledger)
    return finish("long_route", console, ledger)


def _run_route(console: OracleConsole, ledger: OracleLedger) -> None:
    mark(console, ledger, "bedroom_start")
    _reach_lab(console, ledger)
    _select_starter_and_battle(console, ledger)
    _leave_lab_and_reach_viridian(console, ledger)


def _reach_lab(console: OracleConsole, ledger: OracleLedger) -> None:
    _required(console, "walk_to", x=7, y=1, max_steps=80)
    if console.map_id() != 37:
        raise RuntimeError(f"bedroom stair ended on map {console.map_id()}")
    mark(console, ledger, "downstairs_map_37")
    _required(console, "walk_to", x=2, y=7, max_steps=80)
    _press(console, "down", 30)
    _press(console, "down", 30)
    if console.map_id() != 0:
        raise RuntimeError(f"front door did not reach Pallet Town: {snapshot(console)}")
    mark(console, ledger, "pallet_town_outside")
    _required(console, "walk_to", x=8, y=2, max_steps=100)
    oak = _call(console, "walk_to", x=8, y=0, max_steps=100)
    if console.scene() == "dialog":
        mark(console, ledger, "oak_intercepts_on_route_1_approach")
        _required(console, "advance_dialog", max_presses=30)
    elif not oak.ok:
        raise RuntimeError(f"Oak approach failed without interception: {oak.code}")
    if console.map_id() != 40:
        raise RuntimeError(f"Oak did not lead to lab: {oak.code} {snapshot(console)}")
    mark(console, ledger, "oak_leads_to_lab")
    intro = _call(console, "walk_to", x=5, y=10, max_steps=60)
    if console.scene() == "dialog":
        mark(console, ledger, "blue_and_oak_lab_dialogue")
        _required(console, "advance_dialog", max_presses=30)
    if console.scene() != "walk" or (not intro.ok and intro.code != "blocked"):
        raise RuntimeError(f"lab introduction did not settle to walk: {intro.code}")
    mark(console, ledger, "starter_choice_available")


def _select_starter_and_battle(console: OracleConsole, ledger: OracleLedger) -> None:
    _select_starter(console, ledger)
    _run_rival_battle(console, ledger)


def _select_starter(console: OracleConsole, ledger: OracleLedger) -> None:
    _required(console, "walk_to", x=8, y=4, max_steps=30)
    _required(console, "face_direction", direction="north")
    for _ in range(3):
        _call(console, "interact_facing")
    if console.scene() != "dialog":
        raise RuntimeError("starter ball did not open confirmation dialogue")
    _call(console, "advance_dialog", max_presses=1)
    if console.read().options != ["YES", "NO"] or console.read().cursor != "YES":
        raise RuntimeError("starter confirmation differs from the verified route")
    _press(console, "a", 10)
    _call(console, "advance_dialog", max_presses=30)
    if console.read().options != ["YES", "NO"]:
        raise RuntimeError("nickname selection missing after starter choice")
    _press(console, "down", 10)
    _press(console, "a", 10)
    console.tick(360)
    _required(console, "advance_dialog", max_presses=30)
    mark(console, ledger, "bulbasaur_selected_no_nickname")


def _run_rival_battle(console: OracleConsole, ledger: OracleLedger) -> None:
    _call(console, "walk_to", x=4, y=11, max_steps=100)
    if console.scene() == "dialog":
        mark(console, ledger, "blue_challenge_dialogue")
        _required(console, "advance_dialog", max_presses=30)
    if console.scene() == "walk":
        _call(console, "walk_to", x=4, y=11, max_steps=100)
    for _ in range(30):
        if console.scene() == "battle_menu":
            break
        _press(console, "a")
    if console.scene() != "battle_menu":
        raise RuntimeError(f"rival battle menu missing: {snapshot(console)}")
    mark(console, ledger, "mandatory_rival_battle_start")
    rival_position = snapshot(console)
    ledger.encounters.append(
        {
            "kind": "trainer",
            "map_id": rival_position["map_id"],
            "x": rival_position["x"],
            "y": rival_position["y"],
        }
    )
    for _turn in range(30):
        if console.scene() != "battle_menu":
            raise RuntimeError(f"unexpected rival battle state: {console.scene()}")
        _required(console, "battle_fight", move="TACKLE")
        if int(console.memory[W_IS_IN_BATTLE]) == 0:
            break
    if int(console.memory[W_IS_IN_BATTLE]) != 0:
        raise RuntimeError("rival battle exceeded 30 attacks")
    if console.scene() == "dialog":
        _required(console, "advance_dialog", max_presses=30)
    mark(console, ledger, "mandatory_rival_battle_complete")


def _leave_lab_and_reach_viridian(console: OracleConsole, ledger: OracleLedger) -> None:
    _call(console, "walk_to", x=5, y=8, max_steps=80)
    approach = _required(console, "walk_to", x=5, y=9, max_steps=80)
    if approach.code != "ok":
        raise RuntimeError(f"lab exit corridor failed: {approach.code}")
    _required(console, "exit_map", target_warp=-1)
    if console.map_id() != 0:
        raise RuntimeError("lab exit did not return to Pallet")
    mark(console, ledger, "lab_exit_to_pallet")
    _required(console, "walk_to", x=8, y=0, max_steps=150)
    if console.map_id() != 12:
        raise RuntimeError("Pallet north exit did not reach Route 1")
    mark(console, ledger, "route_1_entry")
    for _attempt in range(20):
        if console.map_id() == 1:
            break
        if int(console.memory[W_IS_IN_BATTLE]) != 0:
            state = snapshot(console)
            ledger.encounters.append(
                {"kind": "wild", "map_id": state["map_id"], "x": state["x"], "y": state["y"]}
            )
            for _ in range(40):
                if console.scene() == "battle_menu":
                    break
                _press(console, "a")
            view = battle_view(console.memory)
            if view is not None and view.trainer:
                raise RuntimeError("unexpected trainer battle on Route 1")
            _required(console, "battle_run")
            continue
        route = _required(console, "walk_to", x=13, y=0, max_steps=180)
        if (
            console.map_id() != 1
            and int(console.memory[W_IS_IN_BATTLE]) == 0
            and route.code not in {"ok", "map_changed"}
        ):
            raise RuntimeError(f"Route 1 path failed: {route.code}")
    if console.map_id() != 1:
        raise RuntimeError("Route 1 north path did not reach Viridian")
    mark(console, ledger, "viridian_city_arrival")
    return None


def generate_start(
    rom: Path, keys_path: Path | None = None
) -> tuple[bytes, bytes, list[dict[str, Any]]]:
    from evals.agent_short_goal_run.dataset.build.long_start import KEYS_PATH, generate_pair

    return generate_pair(rom, keys_path or KEYS_PATH)
