"""验证模拟器状态的原子保存出口。"""

from __future__ import annotations

import hashlib
import importlib
from pathlib import Path
from typing import Any, BinaryIO

import pytest


class _PyBoy:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail

    def save_state(self, stream: BinaryIO) -> None:
        stream.write(b"partial")
        if self.fail:
            raise OSError("simulated save failure")
        stream.write(b"-state")


@pytest.fixture
def world() -> Any:
    module = importlib.import_module("pokemon_agent.world.pyboy_world")
    instance = object.__new__(module.PyBoyWorld)
    instance._pyboy = _PyBoy()
    return instance


def test_save_state_writes_state_and_returns_path_and_size(world: Any, tmp_path: Path) -> None:
    target = tmp_path / "saved.state"

    saved_path, size = world.save_state(str(target))

    content = target.read_bytes()
    first_hash = hashlib.sha256(content).hexdigest()
    second_hash = hashlib.sha256(target.read_bytes()).hexdigest()
    assert Path(saved_path) == target.resolve()
    assert size == len(content)
    assert content == b"partial-state"
    assert first_hash == second_hash


def test_save_state_rejects_missing_parent_without_leaving_files(
    world: Any, tmp_path: Path
) -> None:
    target = tmp_path / "missing" / "saved.state"

    with pytest.raises(FileNotFoundError):
        world.save_state(str(target))

    assert not target.parent.exists()


def test_save_state_cleans_up_temporary_file_after_mid_write_failure(
    world: Any, tmp_path: Path
) -> None:
    world._pyboy = _PyBoy(fail=True)
    target = tmp_path / "saved.state"

    with pytest.raises(OSError, match="simulated save failure"):
        world.save_state(str(target))

    assert not target.exists()
    assert list(tmp_path.iterdir()) == []
