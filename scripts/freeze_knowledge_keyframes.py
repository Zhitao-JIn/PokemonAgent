"""用固定按键脚本冻结 PyBoy 中途画面并核验重放。"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Annotated, Literal, Protocol

from pyboy.utils import PyBoyException
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from evals.paths import REPO_ROOT
from pokemon_agent.world import FrameObservation

Button = Literal["up", "down", "left", "right", "a", "b", "start", "select"]
FrameId = Annotated[
    str,
    Field(
        pattern=r"^kf_(wild_grass|battle_menu|fight_menu|item_bag|switch_menu|catch_ball_throw"
        r"|shop_buy_menu|shop_confirm|pokecenter_heal|pc_menu|dialogue_choice"
        r"|door_transition)$"
    ),
]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class KeyframeError(RuntimeError):
    """冻结输入、模拟或盘上产物无法核验。"""


class MissingState(KeyframeError):
    """来源存档或待验证的关键帧无法读取。"""


class StateHashMismatch(KeyframeError):
    """来源存档或已冻结产物的 SHA-256 与清单不一致。"""


class SimulatorLoadFailure(KeyframeError):
    """ROM 或来源存档无法加载。"""


class ReplayFailure(KeyframeError):
    """按键推进、目标画面或重放验证失败。"""


class InputStep(BaseModel):
    """按住按键或空转指定帧数。"""

    button: Button | None
    frames: int = Field(gt=0)


class FrameFacts(BaseModel):
    """评测与重放共享的三项观测。"""

    scene: str
    overlay: str
    map_id: int | None

    @classmethod
    def from_observation(cls, observation: FrameObservation) -> FrameFacts:
        """提取运行期 query 用到的画面事实。"""
        return cls(
            scene=observation.scene.value,
            overlay=observation.facts.overlay_value,
            map_id=observation.place.map_id if observation.place is not None else None,
        )


class KeyframeRecipe(BaseModel):
    """固定来源、输入、画面见证及在该帧成立的查询目标。"""

    frame_id: FrameId
    source_state: str
    source_sha256: Digest
    inputs: list[InputStep] = Field(min_length=1)
    expected: FrameFacts
    options: list[str] = Field(default_factory=list)
    dialog_contains: str = ""
    position: tuple[int, int] | None = None
    goals: list[str] = Field(min_length=1, max_length=2)


class KeyframeRecord(KeyframeRecipe):
    """已冻结的脚本、产物哈希及两次全新模拟器的比较。"""

    state_sha256: Digest
    byte_identical: bool


class Simulator(Protocol):
    """单次重放环境。构造时应从同一份 ROM 开始，关闭时不得写存储。"""

    def load_state(self, state: bytes) -> None:
        """载入非空存档。无法读取时抛出异常。"""
        ...

    def advance(self, step: InputStep) -> None:
        """推进一个输入段。无法完成时抛出异常。"""
        ...

    def observe(self) -> FrameObservation:
        """返回不推进帧的运行期观测。"""
        ...

    def save_state(self) -> bytes:
        """返回当前的完整存档字节。"""
        ...

    def close(self) -> None:
        """释放环境。"""
        ...


SimulatorFactory = Callable[[Path], Simulator]
RECORDS = TypeAdapter(list[KeyframeRecord])
RECIPES = TypeAdapter(list[KeyframeRecipe])


def state_bytes(path: Path, expected: str) -> bytes:
    """读取存档并核对原始字节。"""
    try:
        data = path.read_bytes()
    except OSError as error:
        raise MissingState(str(path)) from error
    if not data or sha256(data).hexdigest() != expected:
        raise StateHashMismatch(str(path))
    return data


def check_frame(recipe: KeyframeRecipe, observation: FrameObservation) -> None:
    """核对三项事实及区分同场景子菜单的界面证据。"""
    seen = FrameFacts.from_observation(observation)
    if seen != recipe.expected:
        raise ReplayFailure(f"{recipe.frame_id}: expected {recipe.expected}, got {seen}")
    facts = observation.facts
    if not set(recipe.options).issubset(facts.options):
        raise ReplayFailure(f"{recipe.frame_id}: missing options in {facts.options}")
    if recipe.dialog_contains not in facts.dialog_text:
        raise ReplayFailure(f"{recipe.frame_id}: unexpected dialog {facts.dialog_text!r}")
    if recipe.position is not None:
        place = observation.place
        if place is None or (place.x, place.y) != recipe.position:
            raise ReplayFailure(f"{recipe.frame_id}: unexpected position {place}")


def replay(recipe: KeyframeRecipe, source: bytes, rom: Path, create: SimulatorFactory) -> bytes:
    """启动独立模拟器并重放。输入已校验；画面不正或不推进时抛 ReplayFailure。"""
    try:
        simulator = create(rom)
    except (OSError, RuntimeError, ValueError, PyBoyException) as error:
        raise SimulatorLoadFailure(f"{recipe.frame_id}: {rom}: {error}") from error
    try:
        try:
            simulator.load_state(source)
        except (OSError, RuntimeError, ValueError, PyBoyException) as error:
            raise SimulatorLoadFailure(f"{recipe.frame_id}: {error}") from error
        for index, step in enumerate(recipe.inputs, 1):
            try:
                simulator.advance(step)
            except (OSError, RuntimeError, ValueError, PyBoyException) as error:
                raise ReplayFailure(f"{recipe.frame_id}, step {index}: {error}") from error
        check_frame(recipe, simulator.observe())
        state = simulator.save_state()
        if not state or state == source:
            raise ReplayFailure(f"{recipe.frame_id}: no new state")
        return state
    finally:
        simulator.close()


def source_bytes(root: Path, recipe: KeyframeRecipe) -> bytes:
    """只允许仓库相对路径，防止读到仓库之外的来源。"""
    ref = Path(recipe.source_state)
    path = (root / ref).resolve()
    if ref.is_absolute() or not path.is_relative_to(root.resolve()):
        raise MissingState(recipe.source_state)
    return state_bytes(path, recipe.source_sha256)


def read_recipes(path: Path) -> list[KeyframeRecipe]:
    """读冻结计划或已冻结记录；同一画面标识只允许一条脚本。"""
    try:
        recipes = RECIPES.validate_json(path.read_bytes())
    except (OSError, ValidationError) as error:
        raise KeyframeError(f"{path}: {error}") from error
    if not recipes or len({recipe.frame_id for recipe in recipes}) != len(recipes):
        raise KeyframeError(f"{path}: empty recipes or duplicate frame_id")
    return recipes


def read_records(path: Path) -> list[KeyframeRecord]:
    """读并校验冻结清单。"""
    read_recipes(path)
    try:
        return RECORDS.validate_json(path.read_bytes())
    except (OSError, ValidationError) as error:
        raise KeyframeError(f"{path}: {error}") from error


def freeze(
    recipes: Sequence[KeyframeRecipe],
    root: Path,
    target: Path,
    rom: Path,
    create: SimulatorFactory,
) -> list[KeyframeRecord]:
    """各重放两次，只有全部脚本通过画面核验后才写入新文件。"""
    manifest = target / "keyframes.json"
    paths = [target / "keyframes" / f"{recipe.frame_id}.state" for recipe in recipes]
    if not paths or len(set(paths)) != len(paths):
        raise KeyframeError("empty recipes or duplicate frame_id")
    if any(path.exists() for path in [manifest, *paths]):
        raise FileExistsError(f"freeze requires new files under {target}")
    frozen: list[tuple[KeyframeRecord, bytes]] = []
    for recipe in recipes:
        source = source_bytes(root, recipe)
        first = replay(recipe, source, rom, create)
        second = replay(recipe, source, rom, create)
        record = KeyframeRecord(
            **recipe.model_dump(),
            state_sha256=sha256(first).hexdigest(),
            byte_identical=first == second,
        )
        frozen.append((record, first))
    paths[0].parent.mkdir(parents=True, exist_ok=True)
    for path, (_, state) in zip(paths, frozen, strict=True):
        with path.open("xb") as stream:
            stream.write(state)
    records = [record for record, _ in frozen]
    with manifest.open("xb") as stream:
        stream.write(RECORDS.dump_json(records, indent=2) + b"\n")
    return records


def verify(target: Path, root: Path, rom: Path, create: SimulatorFactory) -> list[str]:
    """重放并比对 SHA-256；已登记字节不稳定的帧使用观测事实。"""
    results: list[str] = []
    for record in read_records(target / "keyframes.json"):
        path = target / "keyframes" / f"{record.frame_id}.state"
        state_bytes(path, record.state_sha256)
        regenerated = replay(record, source_bytes(root, record), rom, create)
        if sha256(regenerated).hexdigest() == record.state_sha256:
            results.append(f"{record.frame_id}: OK (sha256)")
        elif not record.byte_identical:
            results.append(f"{record.frame_id}: OK (scene/overlay/map_id)")
        else:
            raise ReplayFailure(f"{record.frame_id}: replay sha256 differs")
    return results


def pyboy_simulator(rom: Path) -> Simulator:
    """装配本机 PyBoy 及运行期只读观测；测试直接注入工厂。"""
    from pyboy import PyBoy

    from pokemon_agent.world.ram import map_settled, read_terrain
    from pokemon_agent.world.screen_text import read_screen_text
    from pokemon_agent.world.task_perception import observe_task

    class PyBoySimulator:
        def __init__(self, rom: Path) -> None:
            self._rom = rom.read_bytes()
            self._pyboy = PyBoy(str(rom), window="null", no_input=True)
            self._pyboy.set_emulation_speed(0)

        def load_state(self, state: bytes) -> None:
            self._pyboy.load_state(BytesIO(state))

        def advance(self, step: InputStep) -> None:
            if step.button is not None:
                self._pyboy.button(step.button, delay=step.frames)
            if not self._pyboy.tick(step.frames):
                raise ReplayFailure("PyBoy stopped during replay")

        def observe(self) -> FrameObservation:
            memory = self._pyboy.memory
            terrain = read_terrain(memory) if map_settled(memory) else None
            return observe_task(
                terrain, read_screen_text(memory), b"", memory=memory, rom=self._rom, closed=False
            ).observation

        def save_state(self) -> bytes:
            output = BytesIO()
            self._pyboy.save_state(output)
            return output.getvalue()

        def close(self) -> None:
            self._pyboy.stop(save=False)

    return PyBoySimulator(rom)


def main() -> None:
    """从计划生成新文件，或独立重放验证已冻结目录。"""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("freeze", "verify"):
        command = commands.add_parser(name)
        command.add_argument("--rom", type=Path, default=REPO_ROOT / "assets/rom")
        command.add_argument("--dataset", type=Path, required=True)
        if name == "freeze":
            command.add_argument("--recipes", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "freeze":
        records = freeze(
            read_recipes(args.recipes), REPO_ROOT, args.dataset, args.rom, pyboy_simulator
        )
        print(f"Frozen: {len(records)}")
    else:
        print("\n".join(verify(args.dataset, REPO_ROOT, args.rom, pyboy_simulator)))


if __name__ == "__main__":
    main()
