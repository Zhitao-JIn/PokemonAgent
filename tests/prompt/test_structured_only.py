"""实时输入仅带结构化字段。"""

from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.prompt import DecomposeParams, PromptGateway
from pokemon_agent.schemas.harness import FromHarnessToBrainToolDecomposeReq
from pokemon_agent.schemas.memory import ActMemory
from pokemon_agent.world import (
    TERRAIN_MEANING,
    Facts,
    FrameObservation,
    PlaceInWorld,
    ScreenText,
    TaskScene,
)
from pokemon_agent.world.screen_text import overlay_of


def observation() -> FrameObservation:
    return FrameObservation(
        step=0,
        scene=TaskScene.WALK,
        place=PlaceInWorld(map_id=12, x=3, y=4),
        facts=Facts(
            overlay=Facts.Overlay.CHOICE,
            map_id=12,
            neighbor_cells={"up": "#", "down": ".", "left": "G", "right": "N"},
            cells=["##########"] * 9,
            options=["YES", "NO"],
            option_grid=[["YES"], ["NO"]],
            cursor_cell=(1, 0),
            option_annotations=["×2", ""],
            battle_status=None,
        ),
    )


def test_real_decomposition_entry_accepts_observation_without_status() -> None:
    req = FromHarnessToBrainToolDecomposeReq.model_validate(
        {
            "goal": {"goal": "g", "success_criteria": "c"},
            "observation": observation().model_dump(mode="json"),
            "max_tasks": 1,
        }
    )

    params = DecomposeParams.model_validate(
        {**req.model_dump(mode="json"), "terrain_meanings": TERRAIN_MEANING}
    )

    assert "status" not in req.observation.model_dump()
    assert "status" not in params.observation.model_dump()
    text = PromptGateway(DEFAULT_PROMPT_REGISTRY).render("decompose", params).text
    assert "- overlay: choice" in text
    assert "YES" in text and "NO" in text
    assert "全局坐标 地图12 x=3 y=4" not in text.split("## 当前现场", 1)[1]


def test_live_overlay_prevents_empty_facts_status_fallback() -> None:
    assert overlay_of(ScreenText()) is Facts.Overlay.NONE
    assert "status" not in FrameObservation.model_fields
    assert "status" not in ActMemory.Observation.model_fields
    assert not {"where", "neighbors", "walk_map"} & Facts.model_fields.keys()
    assert not {"where", "neighbors", "walk_map"} & ActMemory.Observation.Facts.model_fields.keys()
