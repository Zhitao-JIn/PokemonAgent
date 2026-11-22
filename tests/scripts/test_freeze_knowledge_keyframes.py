"""以注入的模拟器示范关键帧冻结和独立验证。"""

from hashlib import sha256
from pathlib import Path

import pytest

from pokemon_agent.world import FrameObservation
from scripts.freeze_knowledge_keyframes import (
    FrameFacts,
    InputStep,
    KeyframeRecipe,
    ReplayFailure,
    StateHashMismatch,
    freeze,
    read_records,
    verify,
)


class FakeSimulator:
    """读写内存字节，用输入推进产生不同存档。"""

    def __init__(self) -> None:
        self.state = b""

    def load_state(self, state: bytes) -> None:
        self.state = state

    def advance(self, step: InputStep) -> None:
        self.state += f"/{step.button}:{step.frames}".encode()

    def observe(self) -> FrameObservation:
        return FrameObservation.model_validate(
            {"step": 0, "scene": "walk", "facts": {"overlay": "none"}, "done": False}
        )

    def save_state(self) -> bytes:
        return self.state

    def close(self) -> None:
        self.state = b""


def create_fake(rom: Path) -> FakeSimulator:
    """测试只接收注入的路径，无需真实 ROM。"""
    assert rom.name == "injected-rom"
    return FakeSimulator()


def recipe_at(root: Path) -> KeyframeRecipe:
    """创建冻结计划和它引用的假起点。"""
    source = root / "source.state"
    source.write_bytes(b"source")
    return KeyframeRecipe(
        frame_id="kf_wild_grass",
        source_state=source.name,
        source_sha256=sha256(b"source").hexdigest(),
        inputs=[InputStep(button="up", frames=8), InputStep(button=None, frames=20)],
        expected=FrameFacts(scene="walk", overlay="none", map_id=None),
        goals=["在草里走动"],
    )


def test_freeze_records_the_source_inputs_and_byte_identical_replay(tmp_path: Path) -> None:
    """冻结产物记录足够信息，让 verify 从同一个来源独立重放。"""
    recipe = recipe_at(tmp_path)
    rom, output = tmp_path / "injected-rom", tmp_path / "frozen"

    [record] = freeze([recipe], tmp_path, output, rom, create_fake)
    result = verify(output, tmp_path, rom, create_fake)

    assert read_records(output / "keyframes.json") == [record]
    assert record.source_sha256 == recipe.source_sha256
    assert record.inputs == recipe.inputs
    assert record.byte_identical
    assert record.state_sha256 == sha256(b"source/up:8/None:20").hexdigest()
    assert result == ["kf_wild_grass: OK (sha256)"]


def test_freeze_stops_when_the_expected_midpoint_is_not_reached(tmp_path: Path) -> None:
    """失败的输入脚本不会留下一个可误读成成功的冻结目录。"""
    recipe = recipe_at(tmp_path)
    recipe.expected.scene = "battle_menu"
    rom, output = tmp_path / "injected-rom", tmp_path / "frozen"

    with pytest.raises(ReplayFailure, match="battle_menu"):
        freeze([recipe], tmp_path, output, rom, create_fake)

    assert not output.exists()


def test_verify_rejects_a_changed_source_before_replay(tmp_path: Path) -> None:
    """即使旧产物仍可读，重放来源的字节也必须和记录一致。"""
    recipe = recipe_at(tmp_path)
    rom, output = tmp_path / "injected-rom", tmp_path / "frozen"
    freeze([recipe], tmp_path, output, rom, create_fake)
    (tmp_path / recipe.source_state).write_bytes(b"changed")

    with pytest.raises(StateHashMismatch, match="source.state"):
        verify(output, tmp_path, rom, create_fake)
