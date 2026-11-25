"""Exercise situation assembly with network access disabled."""

from __future__ import annotations

import http.client
import json
import time
import urllib.request
from collections.abc import Iterator, Sequence

import httpx
import pytest

from pokemon_agent.harness.memory_reads import build_situation
from pokemon_agent.world import FrameObservation, PlaceInWorld, RamReadout, TaskScene
from pokemon_agent.world.interface.domain.ram_readout import DecodedText, MenuVars, PartyMon

MODEL_REQUEST_ATTEMPTS: list[str] = []


@pytest.fixture(autouse=True)
def no_model_guard(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Block provider HTTP transports without importing or constructing providers."""
    attempt_start = len(MODEL_REQUEST_ATTEMPTS)

    def forbidden(*_args: object, **_kwargs: object) -> None:
        MODEL_REQUEST_ATTEMPTS.append("provider HTTP transport")
        raise AssertionError("model or network request attempted in progressive smoke test")

    monkeypatch.setattr(urllib.request, "urlopen", forbidden)
    monkeypatch.setattr(http.client.HTTPConnection, "request", forbidden)
    monkeypatch.setattr(httpx.Client, "request", forbidden)
    monkeypatch.setattr(httpx.AsyncClient, "request", forbidden)
    yield MODEL_REQUEST_ATTEMPTS
    assert len(MODEL_REQUEST_ATTEMPTS) == attempt_start


@pytest.mark.parametrize("layer", ["run", "episode", "task"])
def test_situation_smoke_uses_whitelisted_observation_and_ram_fields(layer: str) -> None:
    observation = FrameObservation(
        step=2,
        place=PlaceInWorld(map_id=12, x=3, y=7),
        scene=TaskScene.WALK,
        facts={
            "scene": None,
            "dialog_text": "must not be copied",
            "options": ["must not be copied"],
            "facing": "north",
        },
    )
    ram = RamReadout(
        evaluation=None,
        in_battle=False,
        covered=True,
        text_source="decode",
        menu=MenuVars(current_item=1, max_item=3, top_x=0),
        money=125,
        bag=[],
        party=[PartyMon(species=25, level=8, hp=20, max_hp=24, status="ok")],
        decoded=DecodedText(dialog_text="private dialogue", options=["private option"], cursor="A"),
    )

    situation = build_situation(f"{layer} objective", observation, ram)

    assert situation == (
        f"goal: {layer} objective\nmap_id: 12\nscene: walk\n"
        "party: species_id=25, level=8, hp=20/24, status=ok\n"
        "money: 125\nin_battle: false"
    )
    assert all(
        value not in situation for value in ("x=3", "y=7", "dialog", "option", "has_recovery_item")
    )


def test_situation_smoke_omits_scene_when_observation_is_none() -> None:
    assert build_situation("objective", None) == "goal: objective"


def test_scripted_progressive_smoke_never_triggers_model_or_network_guards(
    no_model_guard: Sequence[str],
) -> None:
    assert no_model_guard == []
    assert MODEL_REQUEST_ATTEMPTS == []
