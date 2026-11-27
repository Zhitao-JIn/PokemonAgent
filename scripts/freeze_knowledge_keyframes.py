"""用固定按键脚本冻结 PyBoy 中途画面并核验重放。"""

from __future__ import annotations

import argparse
from io import BytesIO
from pathlib import Path

from evals.paths import REPO_ROOT
from pokemon_agent.world import FrameObservation
from scripts.knowledge_keyframes import (
    InputStep,
    ReplayFailure,
    Simulator,
    freeze,
    read_recipes,
    verify,
)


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
