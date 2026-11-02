from __future__ import annotations

from pathlib import Path
from typing import Any

from pokemon_agent.world.pyboy_world import PyBoyWorld
from pokemon_agent.world.scripts.engine import ScriptResult, ScriptRun

from .adaptive import _approach_customer, _npc_position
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


def _call(console: OracleConsole, name: str, script: str, **args: str | int) -> ScriptResult:
    return console.run_script(script, args)


def _finish(name: str, console: OracleConsole, ledger: OracleLedger) -> OracleResult:
    return finish(name, console, ledger)


def _idle(console: OracleConsole, frames: int) -> None:
    if frames:
        console.world.evolve(frames)
        console.frames += frames


def run_m2(
    world_or_state: OracleConsole | PyBoyWorld | str | Path | bytes, *, idle_frames: int = 0
) -> OracleResult:
    if not isinstance(world_or_state, OracleConsole):
        with world_session(world_or_state, task_id="M2") as started:
            return run_m2(started, idle_frames=idle_frames)
    console = world_or_state
    ledger = new_ledger(console)
    _idle(console, idle_frames)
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
    boundaries = {1: "healed", 4: "purchase", 7: "returned"}
    for index, (name, args) in enumerate(actions):
        result = _call(console, "M2", name, **args)
        if not result.ok and not (name == "walk_to" and result.code == "map_changed"):
            raise RuntimeError(f"M2 stopped at {name}: {result.code}")
        if index in boundaries:
            mark(console, ledger, boundaries[index])
    return _finish("M2", console, ledger)


def run_m3(
    world_or_state: OracleConsole | PyBoyWorld | str | Path | bytes, *, idle_frames: int = 0
) -> OracleResult:
    if not isinstance(world_or_state, OracleConsole):
        with world_session(world_or_state, task_id="M3") as started:
            return run_m3(started, idle_frames=idle_frames)
    console = world_or_state
    ledger = new_ledger(console)
    _idle(console, idle_frames)
    fight = _call(console, "M3", "battle_fight", move="TACKLE")
    if not fight.ok:
        raise RuntimeError(f"M3 Tackle failed: {fight.code}")
    _call(console, "M3", "battle_use_item", item="POKé BALL")
    if console.read().options != ["YES", "NO"]:
        raise RuntimeError("M3 capture did not reach nickname choice")
    _manual(console, "down")
    _manual(console, "a")
    route = _call(console, "M3", "walk_to", x=13, y=0, max_steps=120)
    if route.code != "map_changed" or console.map_id() != 1:
        raise RuntimeError(f"M3 route home failed: {route.code} map={console.map_id()}")
    mark(console, ledger, "arrive_viridian")
    walk = _call(console, "M3", "walk_to", x=23, y=25, max_steps=100)
    heal = _call(console, "M3", "heal_at_center", max_steps=80)
    if not (walk.ok or walk.code == "map_changed") or not heal.ok:
        raise RuntimeError("M3 center treatment failed")
    mark(console, ledger, "healed")
    return _finish("M3", console, ledger)


def sample_m3_tackle(console: OracleConsole, *, idle_frames: int = 0) -> dict[str, Any]:
    _idle(console, idle_frames)
    before = snapshot(console)
    result = _call(console, "M3-tackle-sample", "battle_fight", move="TACKLE")
    return {
        "idle_frames": idle_frames,
        "code": result.code,
        "ok": result.ok,
        "before": before,
        "after": snapshot(console),
        "keys": len(console.keypresses),
        "frames": console.frames,
    }


def sample_m3_capture(console: OracleConsole, *, idle_frames: int = 0) -> dict[str, Any]:
    _idle(console, idle_frames)
    before = snapshot(console)
    result = _call(console, "M3-capture-sample", "battle_use_item", item="POKé BALL")
    after = snapshot(console)
    captured = after["scene"] == "dialog" or "YES" in console.read().options
    return {
        "idle_frames": idle_frames,
        "code": result.code,
        "ok": result.ok,
        "captured": captured,
        "before": before,
        "after": after,
        "keys": len(console.keypresses),
        "frames": console.frames,
    }


def _manual(console: OracleConsole, key: str) -> None:
    run = ScriptRun(console, budget=1, start_map_id=console.map_id(), start_pos=console.pos())
    run.press(key)


def _select_current_options(console: OracleConsole, target: str) -> None:
    options = console.read().options
    if target not in options:
        raise RuntimeError(f"menu target {target!r} not in current options {options}")
    current = options.index(console.read().cursor) if console.read().cursor in options else 0
    target_index = options.index(target)
    for _ in range((target_index - current) % len(options)):
        _manual(console, "down")
    _manual(console, "a")


def _bag_use(console: OracleConsole, item: str, pokemon: str) -> None:
    _select_current_options(console, item)
    if "USE" in console.read().options:
        _select_current_options(console, "USE")
    _select_current_options(console, pokemon)


def run_m1(
    world_or_state: OracleConsole | PyBoyWorld | str | Path | bytes, *, idle_frames: int = 0
) -> OracleResult:
    if not isinstance(world_or_state, OracleConsole):
        with world_session(world_or_state, task_id="M1") as started:
            return run_m1(started, idle_frames=idle_frames)
    console = world_or_state
    ledger = new_ledger(console)
    _idle(console, idle_frames)
    stages = (
        ("viridian_to_route1", 21, 36, 12),
        ("route1_north", 15, 20, 12),
        ("route1_mid", 15, 26, 12),
        ("route1_south", 11, 26, 12),
        ("pallet", 13, 33, 0),
        ("oak_lab", 12, 11, 40),
    )
    for label, target_x, target_y, target_map in stages:
        for _attempt in range(30):
            result = _call(console, "M1", "walk_to", x=target_x, y=target_y, max_steps=250)
            if result.code != "battle_started":
                break
            state = snapshot(console)
            ledger.encounters.append({"map_id": state["map_id"], "x": state["x"], "y": state["y"]})
            for _ in range(50):
                if console.scene() == "battle_menu":
                    break
                _manual(console, "a")
            if console.scene() != "battle_menu":
                raise RuntimeError("M1 encounter battle menu did not appear")
            escape = _call(console, "M1", "battle_run")
            wait = _call(console, "M1", "wait_until_scene", scene="walk", timeout_s=10)
            if not escape.ok or not wait.ok:
                raise RuntimeError(f"M1 encounter escape failed: {escape.code}/{wait.code}")
        else:
            raise RuntimeError(f"M1 encounter retry limit at {label}")
        if result.code not in {"ok", "map_changed"} or console.map_id() != target_map:
            raise RuntimeError(f"M1 stopped at {label}: {result.code}, map={console.map_id()}")
        mark(console, ledger, label)
    return _finish("M1", console, ledger)


def run_m4(
    world_or_state: OracleConsole | PyBoyWorld | str | Path | bytes, *, idle_frames: int = 0
) -> OracleResult:
    if not isinstance(world_or_state, OracleConsole):
        with world_session(world_or_state, task_id="M4") as started:
            return run_m4(started, idle_frames=idle_frames)
    console = world_or_state
    ledger = new_ledger(console)
    _idle(console, idle_frames)
    _check_m4_clerk(console, ledger)
    _talk_to_m4_customers(console, ledger)
    _finish_m4_shopping(console, ledger)
    return _finish("M4", console, ledger)


def _check_m4_clerk(console: OracleConsole, ledger: OracleLedger) -> None:
    # 复核版先验证店员不是包裹触发源，再沿用两名顾客、治疗与购买路线。
    for script, args in (
        ("walk_to", {"x": 2, "y": 5, "max_steps": 40}),
        ("face_direction", {"direction": "west"}),
        ("interact_facing", {}),
        ("shop_quit", {}),
    ):
        result = _call(console, "M4", script, **args)
        if not result.ok and result.code not in {"no_response", "map_changed", "choice_presented"}:
            raise RuntimeError(f"M4 clerk check failed: {script} {result.code}")
    mark(console, ledger, "clerk_nonparcel_check")


def _talk_to_m4_customers(console: OracleConsole, ledger: OracleLedger) -> None:
    for picture_id in (4, 7):
        for _attempt in range(12):
            direction = _approach_customer(console, picture_id)
            _call(console, "M4", "face_direction", direction=direction)
            npc_x, npc_y = _npc_position(console, picture_id)
            player = console.pos()
            if abs(npc_x - player.x) + abs(npc_y - player.y) != 1:
                continue
            result = _call(console, "M4", "talk_to_adjacent_npc", direction=direction)
            observed_text = any(item.dialog_text for item in result.observations)
            if result.code == "no_target":
                continue
            if not result.ok and not (result.code == "no_response" and observed_text):
                raise RuntimeError(f"M4 customer {picture_id} interaction failed: {result.code}")
            break
        else:
            raise RuntimeError(f"M4 could not catch up to moving customer {picture_id}")
        mark(console, ledger, f"customer_{picture_id}")
        for _ in range(4):
            if not console.read().dialog_text:
                break
            _manual(console, "a")


def _finish_m4_shopping(console: OracleConsole, ledger: OracleLedger) -> None:
    actions = (
        ("exit_map", {"target_warp": -1}),
        ("walk_to", {"x": 23, "y": 25, "max_steps": 100}),
        ("heal_at_center", {"max_steps": 80}),
        ("exit_map", {"target_warp": -1}),
        ("walk_to", {"x": 29, "y": 19, "max_steps": 100}),
        ("buy_item", {"item": "ANTIDOTE", "count": 1}),
        ("shop_quit", {}),
    )
    for script, args in actions:
        result = _call(console, "M4", script, **args)
        if not result.ok and not (script == "walk_to" and result.code == "map_changed"):
            raise RuntimeError(f"M4 failed at {script}: {result.code}")
        if script == "heal_at_center":
            mark(console, ledger, "healed")
        elif script == "buy_item":
            mark(console, ledger, "antidote_bought")


def run_m5(
    world_or_state: OracleConsole | PyBoyWorld | str | Path | bytes, *, idle_frames: int = 0
) -> OracleResult:
    if not isinstance(world_or_state, OracleConsole):
        with world_session(world_or_state, task_id="M5") as started:
            return run_m5(started, idle_frames=idle_frames)
    console = world_or_state
    ledger = new_ledger(console)
    _idle(console, idle_frames)
    actions = (
        ("walk_to", {"x": 29, "y": 19, "max_steps": 120}),
        ("buy_item", {"item": "ANTIDOTE", "count": 1}),
        ("shop_quit", {}),
        ("exit_map", {"target_warp": -1}),
        ("walk_to", {"x": 20, "y": 26, "max_steps": 100}),
        ("open_menu_to", {"target": "ITEM"}),
    )
    for script, args in actions:
        result = _call(console, "M5", script, **args)
        if not result.ok and not (script == "walk_to" and result.code == "map_changed"):
            raise RuntimeError(f"M5 failed at {script}: {result.code}")
        if script == "buy_item":
            mark(console, ledger, "antidote_bought")
    _bag_use(console, "POTION", "PIDGEY")
    _call(console, "M5", "advance_dialog", max_presses=30)
    _call(console, "M5", "open_menu_to", target="ITEM")
    _bag_use(console, "ANTIDOTE", "PIDGEY")
    _call(console, "M5", "advance_dialog", max_presses=30)
    mark(console, ledger, "poison_cured")
    return _finish("M5", console, ledger)
