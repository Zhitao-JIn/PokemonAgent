"""可复现的长期包裹托付与交付路线。"""

from __future__ import annotations

from pathlib import Path

from pokemon_agent.world.pyboy_world import PyBoyWorld
from pokemon_agent.world.scripts.engine import ScriptResult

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
    "clerk_prompt",
    "accepted_parcel",
    "left_mart",
    "entered_route_1",
    "entered_pallet_town",
    "entered_oak_lab",
    "parcel_removed",
    "delivery_text",
)


def _call(console: OracleConsole, script: str, **args: str | int) -> ScriptResult:
    return console.run_script(script, args)


def _required(console: OracleConsole, script: str, **args: str | int) -> ScriptResult:
    result = _call(console, script, **args)
    if not result.ok and result.code not in {"map_changed", "battle_started"}:
        raise RuntimeError(f"long parcel {script} failed: {result.code} {result.data}")
    return result


def _mark(console: OracleConsole, ledger: OracleLedger, name: str) -> None:
    if name not in MILESTONE_NAMES:
        raise ValueError(f"unknown parcel milestone: {name}")
    mark(console, ledger, name)


def run(
    world_or_state: OracleConsole | PyBoyWorld | str | Path | bytes,
    *,
    idle_frames: int = 0,
) -> OracleResult:
    """从状态路径或现有 world 执行固定交付路线。"""
    if not isinstance(world_or_state, OracleConsole):
        with world_session(world_or_state, task_id="long-parcel") as started:
            return run(started, idle_frames=idle_frames)
    console = world_or_state
    ledger = new_ledger(console)
    if idle_frames:
        console.world.evolve(idle_frames)
        console.frames += idle_frames
    _mark(console, ledger, "clerk_prompt")
    _required(console, "advance_dialog", max_presses=20)
    _mark(console, ledger, "accepted_parcel")
    _required(console, "advance_dialog", max_presses=20)
    _required(console, "exit_map")
    _mark(console, ledger, "left_mart")
    _required(console, "walk_to", x=21, y=36, max_steps=250)
    _mark(console, ledger, "entered_route_1")
    while True:
        approach = _call(console, "walk_to", x=13, y=33, max_steps=250)
        if approach.code != "battle_started":
            if approach.code != "map_changed" or console.map_id() != 0:
                raise RuntimeError(f"Pallet route failed: {approach.code} {snapshot(console)}")
            break
        state = snapshot(console)
        ledger.encounters.append(
            {"kind": "wild", "map_id": state["map_id"], "x": state["x"], "y": state["y"]}
        )
        dialog = _required(console, "advance_dialog", max_presses=1)
        if dialog.code != "battle_started" or console.scene() != "battle_menu":
            raise RuntimeError(f"wild battle menu missing: {dialog.code}")
        escape = _required(console, "battle_run")
        if not escape.ok:
            raise RuntimeError(f"wild battle escape failed: {escape.code}")
    _mark(console, ledger, "entered_pallet_town")
    _required(console, "walk_to", x=12, y=11, max_steps=250)
    _mark(console, ledger, "entered_oak_lab")
    _required(console, "walk_to", x=5, y=3, max_steps=100)
    _required(console, "face_direction", direction="north")
    _required(console, "interact_facing")
    _required(console, "advance_dialog", max_presses=60)
    _mark(console, ledger, "parcel_removed")
    _required(console, "face_direction", direction="east")
    _required(console, "interact_facing")
    _required(console, "advance_dialog", max_presses=80)
    _mark(console, ledger, "delivery_text")
    return finish("long_parcel", console, ledger)


__all__ = ["MILESTONE_NAMES", "run"]
