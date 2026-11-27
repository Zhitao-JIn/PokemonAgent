"""The active frame renders the same terrain from current structured fields."""

from __future__ import annotations

import pytest
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY

from pokemon_agent.prompt import PromptGateway
from tests._doubles.prompt_examples.layout_examples import examples


@pytest.mark.parametrize(
    ("screen", "terrain_was_visible"),
    [("", True), ("CURRENT SCREEN TEXT", False)],
)
def test_terrain_projection_matches_the_previous_visibility_rule(
    screen: str, terrain_was_visible: bool
) -> None:
    params = examples()["decide_action"].model_copy(deep=True)
    params.observation.facts.cells = ["##########"] * 9
    params.observation.facts.screen = screen

    rendered = PromptGateway(DEFAULT_PROMPT_REGISTRY).render("decide_action", params).text

    expected_rows = [
        f"y={y: <2} {('####@#####' if y == 3 else '##########')}  (x=-2..7)" for y in range(-1, 8)
    ]
    legacy_visibility = bool(params.observation.facts.cells) and not bool(screen)

    assert legacy_visibility is terrain_was_visible
    assert all(row in rendered for row in expected_rows) is terrain_was_visible
