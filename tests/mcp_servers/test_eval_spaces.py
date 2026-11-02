"""评测空间的文件隔离与关闭行为。"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import cast

import pytest

from pokemon_agent.mcp_servers.eval_spaces import EvalSpaces
from pokemon_agent.memory.recall import MemoryCapability


def test_spaces_keep_seed_and_writes_separate(tmp_path: Path) -> None:
    registry = EvalSpaces(tmp_path, lambda root: cast(MemoryCapability, root))
    first = registry.create({"knowledge_memory/a.md": b"first"})
    second = registry.create({"knowledge_memory/a.md": b"second"})

    def write_and_read(capability: MemoryCapability) -> bytes:
        root = cast(Path, capability)
        (root / "record.json").write_text("one", encoding="utf-8")
        return (root / "knowledge_memory/a.md").read_bytes()

    assert registry.call(first, write_and_read) == b"first"
    assert (
        registry.call(second, lambda cap: (cast(Path, cap) / "knowledge_memory/a.md").read_bytes())
        == b"second"
    )
    assert not registry.call(second, lambda cap: (cast(Path, cap) / "record.json").exists())
    registry.close(first)
    with pytest.raises(KeyError):
        registry.call(first, lambda cap: cap)
    registry.close(second)


@pytest.mark.parametrize("name", ["../escape", "/absolute", "a/../b", "a\\b", "C:/outside"])
def test_space_rejects_escaping_paths(tmp_path: Path, name: str) -> None:
    registry = EvalSpaces(tmp_path, lambda root: cast(MemoryCapability, root))

    with pytest.raises(ValueError):
        registry.create({name: b"x"})

    assert not list(tmp_path.iterdir())


def test_close_waits_for_inflight_operation(tmp_path: Path) -> None:
    registry = EvalSpaces(tmp_path, lambda root: cast(MemoryCapability, root))
    token = registry.create({})
    entered = threading.Event()
    release = threading.Event()
    closed = threading.Event()

    def operation(_capability: MemoryCapability) -> None:
        entered.set()
        assert release.wait(5)

    worker = threading.Thread(target=lambda: registry.call(token, operation))
    worker.start()
    assert entered.wait(5)
    closer = threading.Thread(target=lambda: (registry.close(token), closed.set()))
    closer.start()

    assert not closed.wait(0.1)
    release.set()
    worker.join(5)
    closer.join(5)
    assert closed.is_set()
