"""固定 memory expansion 策略的用法示范。"""

import pytest

from pokemon_agent.brain import Brain, CatalogEntry
from pokemon_agent.brain.interface import BrainLlmConfig


def _entry(identifier: str) -> CatalogEntry:
    return CatalogEntry(id=identifier, kind="task", goal="g", headline="h", keys=[], summary="s")


def test_fixed_selector_expands_every_unseen_catalog_entry_in_order() -> None:
    brain = Brain()

    assert brain.select_expansion(
        purpose="task.background",
        situation="",
        catalog=[_entry("a"), _entry("b"), _entry("c")],
        expanded=["b"],
        rounds_left=1,
    ).expand == ["a", "c"]


@pytest.mark.parametrize("catalog, rounds_left", [([], 1), ([_entry("a")], 0)])
def test_fixed_selector_returns_no_ids_for_empty_or_exhausted_selection(
    catalog: list[CatalogEntry], rounds_left: int
) -> None:
    choice = Brain().select_expansion(
        purpose="task.background",
        situation="",
        catalog=catalog,
        expanded=[],
        rounds_left=rounds_left,
    )

    assert choice.expand == []


def test_progressive_policy_fails_until_its_implementation_exists() -> None:
    with pytest.raises(NotImplementedError, match="task 700"):
        BrainLlmConfig(expansion="progressive")
