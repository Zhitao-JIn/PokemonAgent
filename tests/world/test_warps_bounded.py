from __future__ import annotations

from pokemon_agent.world.interface.domain.map_names import MAP_NAMES
from pokemon_agent.world.interface.domain.place_in_world import PlaceInWorld
from pokemon_agent.world.interface.domain.terrain_map import TerrainMap
from pokemon_agent.world.scripts.navigation import exit_map
from pokemon_agent.world.scripts.tables import WARPS

LEGACY_ENTRY_IDS = {"12", "40", "41", "42"}
UNCOVERED_SOURCE_MAP_IDS = (
    39,
    43,
    44,
    45,
    46,
    48,
    49,
    54,
    55,
    56,
    57,
    58,
    59,
    61,
    62,
    63,
    64,
    65,
    66,
    67,
    68,
    70,
    71,
    72,
    73,
    74,
    76,
    77,
    78,
    79,
    80,
    81,
    82,
    83,
    84,
    85,
    86,
    87,
    88,
    89,
    90,
    91,
    92,
    93,
    94,
    96,
    98,
    99,
    101,
    108,
    119,
    121,
    122,
    123,
    124,
    125,
    126,
    131,
    133,
    134,
    135,
    136,
    137,
    138,
    139,
    140,
    141,
    142,
    143,
    144,
    145,
    146,
    147,
    148,
    149,
    150,
    151,
    152,
    153,
    154,
    155,
    157,
    158,
    159,
    160,
    163,
    164,
    165,
    166,
    167,
    171,
    172,
    177,
    179,
    180,
    182,
    183,
    184,
    185,
    186,
    187,
    188,
    189,
    190,
    191,
    192,
    193,
    195,
    196,
    197,
    199,
    200,
    201,
    202,
    203,
    214,
    215,
    216,
    227,
    229,
    230,
    232,
    236,
    239,
    240,
)


class _EmptyMemory:
    def __getitem__(self, address: int) -> int:
        return 0


class _MapIdOnlyConsole:
    def __init__(self, map_id: int) -> None:
        self._map_id = map_id
        self.memory = _EmptyMemory()

    def map_id(self) -> int:
        return self._map_id

    def pos(self) -> PlaceInWorld:
        return PlaceInWorld(map_id=self._map_id, x=0, y=0)

    def terrain(self) -> TerrainMap:
        from _doubles.world_console import grid_terrain

        return grid_terrain(self.pos(), set())


def test_bounded_warp_table_keeps_legacy_entries_and_satisfies_anchors() -> None:
    assert set(LEGACY_ENTRY_IDS) <= set(WARPS)
    assert WARPS["12"]["edge_exits"][0]["edge"] == "north"
    assert WARPS["12"]["edge_exits"][0]["to_map"] == 1
    assert WARPS["0"]["door_warps"] or WARPS["0"]["edge_exits"]
    assert WARPS["1"]["door_warps"] or WARPS["1"]["edge_exits"]
    assert WARPS["40"]["door_warps"] == [{"x": 4, "y": 11, "dir": "down", "to_map": 0}]
    assert WARPS["42"]["door_warps"] == [{"x": 3, "y": 7, "dir": "down", "to_map": 1}]


def test_new_warp_entries_have_valid_targets_and_the_expected_shape() -> None:
    new_entries = {
        key: value for key, value in WARPS.items() if key.isdigit() and key not in LEGACY_ENTRY_IDS
    }

    assert len(new_entries) == 94
    for entry in new_entries.values():
        assert set(entry) == {"name", "size", "door_warps", "edge_exits"}
        for exit_item in entry["door_warps"] + entry["edge_exits"]:
            assert exit_item["to_map"] in MAP_NAMES


def test_every_uncovered_source_map_without_visible_doors_returns_no_visible_door() -> None:
    assert len(UNCOVERED_SOURCE_MAP_IDS) == 125
    for map_id in UNCOVERED_SOURCE_MAP_IDS:
        assert str(map_id) not in WARPS
        result = exit_map(_MapIdOnlyConsole(map_id))  # type: ignore[arg-type]
        assert not result.ok and result.code == "no_visible_door"
