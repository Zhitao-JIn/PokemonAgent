"""848：固定展开策略已删除——这里只钉住删除后的两个事实。

固定策略（`expansion="fixed"`）让选择器不调模型、把目录一次全展开；改为唯一
的渐进策略后，`Brain` 的展开必须是"有 retrieve provider 才允许调"，且配置面
不再接受这个开关。旧行为没有替代断言可写，删掉的开关只能靠"传了就炸"来钉。
"""

import pytest

from pokemon_agent.brain import Brain, CatalogEntry
from pokemon_agent.brain.interface import BrainLlmConfig


def _entry(identifier: str) -> CatalogEntry:
    return CatalogEntry(id=identifier, kind="task", goal="g", headline="h", keys=[], summary="s")


def test_expansion_requires_a_retrieve_provider() -> None:
    with pytest.raises(AssertionError, match="retrieve provider is required"):
        Brain().select_expansion(
            prompt="generic prompt",
            purpose="task.background",
            situation="",
            catalog=[_entry("a")],
            expanded=[],
            rounds_left=1,
        )


def test_brain_rejects_the_removed_expansion_policy() -> None:
    with pytest.raises(TypeError):
        Brain(expansion="fixed")  # type: ignore[call-arg]


def test_brain_llm_config_rejects_the_removed_expansion_policy() -> None:
    with pytest.raises(TypeError):
        BrainLlmConfig(expansion="fixed")  # type: ignore[call-arg]
