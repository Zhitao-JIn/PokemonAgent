"""store 的构造与显式落盘根。"""

from __future__ import annotations

import pytest
from _doubles.memory import DeterministicEmbedder, OverlapReranker

from pokemon_agent.memory import LocalMemoryStore


def test_store_rejects_unknown_kind(tmp_path) -> None:
    """未知 kind 在构造时即被断言拒绝（四族之外没有落盘点）。"""

    # Arrange / Act / Assert
    with pytest.raises(AssertionError):
        LocalMemoryStore(
            DeterministicEmbedder(),
            OverlapReranker(),
            "not_a_kind",
            tmp_path,
            fuse_multiplier=3,
            fuse_floor=10,
        )


def test_store_creates_kind_directory_under_given_root(tmp_path) -> None:
    """显式 root 下生成 `<root>/<kind>/` 目录（落盘位置就是给定的根）。"""

    # Arrange
    store = LocalMemoryStore(
        DeterministicEmbedder(),
        OverlapReranker(),
        "knowledge_memory",
        tmp_path,
        fuse_multiplier=3,
        fuse_floor=10,
    )

    # Act / Assert
    assert (tmp_path / "knowledge_memory").is_dir()
    assert store.kind == "knowledge_memory"


def test_store_uses_explicit_memory_root(tmp_path) -> None:
    """显式根落在指定目录下。"""

    # Act
    store = LocalMemoryStore(
        DeterministicEmbedder(),
        OverlapReranker(),
        "step_memory",
        tmp_path / "memory",
        fuse_multiplier=3,
        fuse_floor=10,
    )
    store.put({"source": "a"}, {"n": 1})

    # Assert
    assert (tmp_path / "memory" / "step_memory").is_dir()
    assert store.count() == 1
