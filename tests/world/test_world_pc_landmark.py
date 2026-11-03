"""宝可梦中心 PC：贴图格识别、全局地标与交互消费的端到端假件测试。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from pokemon_agent.direct.brain_tool import _reflect_snapshot
from pokemon_agent.world import (
    PC,
    Facts,
    FrameObservation,
    PlaceInWorld,
    TaskScene,
    terrain_legend,
)
from pokemon_agent.world.ram import (
    PC_DESK_TILE,
    POKECENTER_TILESET,
    SUB_TILE,
    W_COLLISION_PTR,
    W_CUR_MAP,
    W_CUR_MAP_TILESET,
    W_GRASS_TILE,
    W_NUM_SIGNS,
    W_NUM_WARPS,
    W_SPRITES,
    W_TILEMAP,
    W_X_COORD,
    W_Y_COORD,
    read_terrain,
)
from pokemon_agent.world.scripts.console_adapter import WorldConsoleAdapter
from pokemon_agent.world.scripts.engine import ScriptRun
from pokemon_agent.world.scripts.movement import walk_to
from pokemon_agent.world.scripts.pathfinding import WalkingMap

SCREEN_COLS, SCREEN_ROWS = 20, 18
COLLISION_LIST = 0xD800
PC_CELL = (4, 3)
PC_PLACE = PlaceInWorld(map_id=41, x=13, y=3)
PLAYER_PLACE = PlaceInWorld(map_id=41, x=13, y=4)


class Mem:
    """字典式内存：未写地址读 0，同时支持整数与切片。"""

    def __init__(self, values: dict[int, int]) -> None:
        self._values = dict(values)

    def __getitem__(self, key: int | slice) -> int | bytes:
        if isinstance(key, slice):
            return bytes(self._values.get(address, 0) for address in range(key.start, key.stop))
        return self._values.get(key, 0)


def _memory(
    *, tileset: int = POKECENTER_TILESET, tile: int = PC_DESK_TILE, grass: int = 0xFF
) -> Mem:
    """构造玩家在 PC 南侧一格、其余地板均可通行的 20×18 屏幕内存。"""
    values = {
        W_COLLISION_PTR: COLLISION_LIST & 0xFF,
        W_COLLISION_PTR + 1: COLLISION_LIST >> 8,
        COLLISION_LIST: 0x01,
        COLLISION_LIST + 1: 0x05,
        COLLISION_LIST + 2: 0x2C,
        COLLISION_LIST + 3: 0xFF,
        W_CUR_MAP: PLAYER_PLACE.map_id,
        W_CUR_MAP_TILESET: tileset,
        W_GRASS_TILE: grass,
        W_NUM_SIGNS: 0,
        W_NUM_WARPS: 0,
        W_X_COORD: PLAYER_PLACE.x,
        W_Y_COORD: PLAYER_PLACE.y,
        W_SPRITES + 9: 4,
    }
    values.update({W_TILEMAP + i: 0x01 for i in range(SCREEN_COLS * SCREEN_ROWS)})
    col, row = PC_CELL
    dc, dr = SUB_TILE
    values[W_TILEMAP + (2 * row + dr) * SCREEN_COLS + 2 * col + dc] = tile
    return Mem(values)


def _console(memory: Mem) -> WorldConsoleAdapter:
    """只提供控制台读 RAM 所需的 PyBoy 外形，不启动模拟器。"""
    pyboy = SimpleNamespace(memory=memory)
    return WorldConsoleAdapter(SimpleNamespace(_pyboy=pyboy))


@pytest.mark.parametrize(
    ("tileset", "tile", "grass", "expected"),
    [
        (POKECENTER_TILESET, PC_DESK_TILE, 0xFF, PC),
        (0, PC_DESK_TILE, 0xFF, "#"),
        (0, 0x20, 0x20, "G"),
        (0, 0x36, 0xFF, "v"),
        (POKECENTER_TILESET, 0x01, 0xFF, "."),
    ],
)
def test_terrain_chain_marks_pc_only_in_pokecenter_without_regressions(
    tileset: int, tile: int, grass: int, expected: str
) -> None:
    terrain = read_terrain(_memory(tileset=tileset, tile=tile, grass=grass))

    assert terrain.at(*PC_CELL) == expected


def test_pc_landmark_uses_the_same_global_coordinate_as_its_map_cell() -> None:
    terrain = read_terrain(_memory())

    marks = [mark for mark in terrain.landmarks() if mark.kind == Facts.Landmark.KIND_PC]

    assert terrain.neighbors()["up"] == PC
    assert [(mark.place.map_id, mark.place.x, mark.place.y) for mark in marks] == [
        (PC_PLACE.map_id, PC_PLACE.x, PC_PLACE.y)
    ]


def test_pc_is_not_a_walkable_or_direct_pathfinding_target() -> None:
    memory = _memory()
    terrain = read_terrain(memory)
    walking = WalkingMap()
    walking.observe(terrain)

    assert walking.next_button((PLAYER_PLACE.x, PLAYER_PLACE.y), (PC_PLACE.x, PC_PLACE.y)) is None

    result = walk_to(_console(memory), PC_PLACE.x, PC_PLACE.y)

    assert not result.ok and result.code == "blocked"
    assert result.data["target_cell"] == PC
    assert result.data["steps_used"] == 0
    assert result.data["final_pos"] == PLAYER_PLACE.model_dump()


def test_object_kind_and_step_facing_object_identify_pc() -> None:
    console = _console(_memory())

    assert console.object_kind(PC_PLACE.x, PC_PLACE.y) == Facts.Landmark.KIND_PC

    run = ScriptRun(console, budget=1, start_map_id=41, start_pos=PLAYER_PLACE)
    run.observe(settled=True)

    facing = run.observations[0].facing_object
    assert facing is not None
    assert facing.kind == Facts.Landmark.KIND_PC and facing.place == PC_PLACE


def test_reflect_snapshot_keeps_pc_as_facing_object() -> None:
    terrain = read_terrain(_memory())
    observation = FrameObservation(
        step=0,
        place=PLAYER_PLACE,
        scene=TaskScene.WALK,
        facts=Facts(
            overlay=Facts.Overlay.NONE,
            facing="north",
            landmarks=terrain.landmarks(),
        ),
    )

    snapshot = _reflect_snapshot(observation, None)

    assert snapshot.facing_object is not None
    assert snapshot.facing_object.kind == Facts.Landmark.KIND_PC
    place = snapshot.facing_object.place
    assert (place.map_id, place.x, place.y) == (PC_PLACE.map_id, PC_PLACE.x, PC_PLACE.y)


def test_terrain_legend_describes_pc() -> None:
    assert f"- `{PC}` 宝可梦中心的 PC，走不过去；面朝它按 A 可以用" in terrain_legend()
