"""固定地图常量映射及 PlaceInWorld 的派生地图名。"""

from __future__ import annotations

from pokemon_agent.world.interface.domain.map_names import MAP_NAMES, map_name
from pokemon_agent.world.interface.domain.place_in_world import PlaceInWorld


def test_map_name_uses_source_anchor_ids() -> None:
    assert {map_id: map_name(map_id) for map_id in (0, 1, 12, 37, 38, 40, 42)} == {
        0: "PALLET_TOWN",
        1: "VIRIDIAN_CITY",
        12: "ROUTE_1",
        37: "REDS_HOUSE_1F",
        38: "REDS_HOUSE_2F",
        40: "OAKS_LAB",
        42: "VIRIDIAN_MART",
    }


def test_map_names_contains_all_source_entries() -> None:
    assert len(MAP_NAMES) == 248


def test_unknown_map_name_is_explicit() -> None:
    assert map_name(999) == "unknown:999"


def test_place_in_world_serializes_derived_map_name() -> None:
    place = PlaceInWorld(map_id=38, x=7, y=2)

    assert place.map_name == "REDS_HOUSE_2F"
    assert place.model_dump() == {
        "map_id": 38,
        "map_name": "REDS_HOUSE_2F",
        "x": 7,
        "y": 2,
    }
