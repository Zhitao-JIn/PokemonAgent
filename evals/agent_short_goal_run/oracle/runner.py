from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from pokemon_agent.world.pyboy_world import PRESS_FRAMES, PyBoyWorld
from pokemon_agent.world.ram import W_CUR_MAP, W_X_COORD, W_Y_COORD
from pokemon_agent.world.readout import read_bag, read_money, read_party
from pokemon_agent.world.scene import W_IS_IN_BATTLE
from pokemon_agent.world.scripts.console_adapter import WorldConsoleAdapter
from pokemon_agent.world.scripts.engine import ScriptResult


class OracleMilestone(BaseModel):
    model_config = ConfigDict(frozen=True)
    name: str
    steps: int
    map_id: int
    x: int
    y: int
    party: tuple[str, ...]


class OracleResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    name: str
    decision_steps: int
    script_calls: int
    internal_keys: int
    simulated_frames: int
    map_changes: tuple[int, ...]
    milestones: tuple[OracleMilestone, ...]
    encounters: tuple[dict[str, Any], ...]
    final: dict[str, Any]
    call_log: tuple[dict[str, Any], ...] = ()
    keypress_log: tuple[str, ...] = ()


@dataclass
class OracleLedger:
    """一次 oracle 调用的累积账本；只统计本调用之后的操作。"""

    start_frames: int
    start_calls: int = 0
    start_keys: int = 0
    start_map_changes: int = 0
    steps: int = 0
    script_calls: int = 0
    internal_keys: int = 0
    map_changes: list[int] = field(default_factory=list)
    milestones: list[OracleMilestone] = field(default_factory=list)
    encounters: list[dict[str, Any]] = field(default_factory=list)


class OracleConsole(WorldConsoleAdapter):
    """WorldConsole 计数适配器。脚本引擎继续负责现行判稳与按键观察。"""

    def __init__(self, world: PyBoyWorld) -> None:
        super().__init__(world)
        self.world = world
        self.frames = 1
        self.script_calls: list[dict[str, Any]] = []
        self.keypresses: list[str] = []
        self._map_change_log: list[int] = []
        self._last_map_id = self.map_id()

    def press(self, key: str) -> None:
        self.keypresses.append(key)
        self.frames += PRESS_FRAMES
        super().press(key)
        self._record_map_change()

    def tick(self, frames: int) -> None:
        self.frames += frames
        super().tick(frames)
        self._record_map_change()

    def run_script(self, name: str, args: dict[str, str | int]) -> ScriptResult:
        call = {
            "index": len(self.script_calls) + 1,
            "name": name,
            "args": dict(args),
            "key_start": len(self.keypresses),
            "frame_start": self.frames,
            "before": snapshot(self),
        }
        self.script_calls.append(call)
        result = super().run_script(name, args)
        self._record_map_change()
        call.update(
            ok=result.ok,
            code=result.code,
            data=result.data,
            key_end=len(self.keypresses),
            frame_end=self.frames,
            after=snapshot(self),
            observations=[item.model_dump(mode="json") for item in result.observations],
        )
        return result

    def _record_map_change(self) -> None:
        current = self.map_id()
        if current != self._last_map_id:
            self._last_map_id = current
            self._map_change_log.append(current)


def open_world(
    world_or_state: PyBoyWorld | str | Path | bytes | None,
    *,
    rom: str | Path | None = None,
    task_id: str = "oracle",
) -> tuple[PyBoyWorld, OracleConsole, bool]:
    """接收已构造 world、state 路径/字节或 None 冷启动，返回统一计数 console。"""
    if isinstance(world_or_state, PyBoyWorld):
        world = world_or_state
        owns_world = False
    else:
        if rom is None:
            rom = Path(__file__).resolve().parents[3] / "assets" / "rom"
        world = PyBoyWorld(
            str(rom),
            state_path=str(world_or_state) if isinstance(world_or_state, (str, Path)) else None,
            watch=False,
            speed=0,
        )
        world.reset(
            task_id=task_id,
            goal="deterministic oracle",
            success_criteria="oracle route completes",
            max_steps=2000,
            start_state=world_or_state if isinstance(world_or_state, bytes) else None,
        )
        owns_world = True
    return world, OracleConsole(world), owns_world


def snapshot(console: OracleConsole) -> dict[str, Any]:
    memory = console.memory
    return {
        "map_id": int(memory[W_CUR_MAP]),
        "x": int(memory[W_X_COORD]),
        "y": int(memory[W_Y_COORD]),
        "scene": console.scene(),
        "party": [mon.model_dump(mode="json") for mon in read_party(memory)],
        "bag": [item.model_dump(mode="json") for item in read_bag(memory)],
        "money": read_money(memory),
        "D74E": int(memory[0xD74E]),
        "in_battle": int(memory[W_IS_IN_BATTLE]),
        "dialog_text": console.read().dialog_text,
    }


def mark(console: OracleConsole, ledger: OracleLedger, name: str) -> OracleMilestone:
    state = snapshot(console)
    milestone = OracleMilestone(
        name=name,
        steps=(len(console.script_calls) - ledger.start_calls)
        + (len(console.keypresses) - ledger.start_keys),
        map_id=state["map_id"],
        x=state["x"],
        y=state["y"],
        party=tuple(
            {153: "BULBASAUR", 36: "PIDGEY"}.get(mon["species"], str(mon["species"]))
            for mon in state["party"]
        ),
    )
    ledger.milestones.append(milestone)
    return milestone


def finish(name: str, console: OracleConsole, ledger: OracleLedger) -> OracleResult:
    calls = len(console.script_calls) - ledger.start_calls
    keys = len(console.keypresses) - ledger.start_keys
    return OracleResult(
        name=name,
        decision_steps=calls + keys,
        script_calls=calls,
        internal_keys=keys,
        simulated_frames=console.frames - ledger.start_frames,
        map_changes=tuple(console._map_change_log[ledger.start_map_changes :]),
        milestones=tuple(ledger.milestones),
        encounters=tuple(ledger.encounters),
        final=snapshot(console),
        call_log=tuple(console.script_calls),
        keypress_log=tuple(console.keypresses),
    )


@contextmanager
def world_session(
    world_or_state: PyBoyWorld | str | Path | bytes | None,
    *,
    rom: str | Path | None = None,
    task_id: str = "oracle",
) -> Iterator[OracleConsole]:
    world, console, owns_world = open_world(world_or_state, rom=rom, task_id=task_id)
    try:
        yield console
    finally:
        if owns_world:
            world._pyboy.stop(False)


def new_ledger(console: OracleConsole) -> OracleLedger:
    return OracleLedger(
        start_frames=console.frames,
        start_calls=len(console.script_calls),
        start_keys=len(console.keypresses),
        start_map_changes=len(console._map_change_log),
    )
