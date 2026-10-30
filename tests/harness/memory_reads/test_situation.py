"""Situation text includes only available structured fields, never frames or routes."""

from pokemon_agent.harness.memory_reads import build_situation
from pokemon_agent.world import FrameObservation, Observation, PlaceInWorld, RamReadout, TaskScene
from pokemon_agent.world.interface.domain.ram_readout import (
    DecodedText,
    MenuVars,
    PartyMon,
)


def test_situation_includes_whitelisted_fields_and_omits_coordinates_and_other_data() -> None:
    observation = FrameObservation(
        step=4,
        place=PlaceInWorld(map_id=12, x=3, y=7),
        scene=TaskScene.WALK,
        facts={
            "scene": "indoor",
            "screen": "screen text must not be copied",
            "dialog_text": "dialog must not be copied",
            "options": ["option must not be copied"],
            "facing": "north",
        },
    )
    ram = RamReadout(
        in_battle=False,
        covered=True,
        text_source="decode",
        menu=MenuVars(current_item=3, max_item=7, top_x=2),
        money=125,
        bag=[],
        party=[PartyMon(species=25, level=8, hp=20, max_hp=24, status="ok")],
        decoded=DecodedText(
            dialog_text="decoded text must not be copied",
            options=["decoded option must not be copied"],
            cursor="decoded cursor must not be copied",
        ),
    )

    text = build_situation("goal text", observation, ram)

    assert text == (
        "goal: goal text\nmap_id: 12\nscene: indoor\n"
        "party: species_id=25, level=8, hp=20/24, status=ok\n"
        "money: 125\nin_battle: false"
    )
    assert "x=3" not in text
    assert "y=7" not in text
    assert "facing" not in text
    assert "screen text" not in text
    assert "dialog" not in text
    assert "option" not in text
    assert "current_item" not in text
    assert "decoded" not in text
    assert "frame" not in text


def test_situation_omits_fields_that_are_unavailable() -> None:
    assert build_situation("goal text", None) == "goal: goal text"
    assert build_situation("", None) == ""


def test_run_and_episode_situation_uses_fact_scene() -> None:
    observation = Observation(step=0, facts={"scene": "indoor"})

    assert build_situation("objective", observation) == "goal: objective\nscene: indoor"


def test_task_situation_uses_facts_scene_instead_of_task_scene() -> None:
    observation = FrameObservation(
        step=0,
        scene=TaskScene.WALK,
        facts={"scene": "battle"},
    )

    assert build_situation("objective", observation) == "goal: objective\nscene: battle"


def test_task_situation_omits_scene_when_facts_scene_is_empty() -> None:
    observation = FrameObservation(step=0, scene=TaskScene.WALK, facts={})

    assert build_situation("objective", observation) == "goal: objective"
