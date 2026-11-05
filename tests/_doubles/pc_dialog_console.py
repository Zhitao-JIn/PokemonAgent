"""按键驱动的帧序列控制台：只有按 `a` 才推进到下一帧，方向键照真实叠层帧一样被吞。

帧来自 `tests/_doubles/pc_modal_frames.py` 的冻结帧，内存也取同一帧的 `wTileMap`，
所以 `classify_scene` 仍判 `pc`。`keys` / `pressed_at` 记录每一次按键与按下时的帧号，
用来钉"入口清理按了几次 A、按在哪一帧上"。
"""

from __future__ import annotations

from _doubles.pc_modal_frames import frame_of, memory_of
from pokemon_agent.world import PlaceInWorld, ScreenText
from pokemon_agent.world.interface import Memory


class PcDialogConsole:
    """`WorldConsole` 替身：帧序列按 `a` 前进，其余按键只记录。"""

    def __init__(
        self, frames: list[str], *, map_id: int = 41, pos: PlaceInWorld | None = None
    ) -> None:
        assert frames, "PcDialogConsole needs at least one frame"
        self._texts = [frame_of(name) for name in frames]
        self._memories: list[Memory] = [memory_of(name) for name in frames]
        self._index = 0
        self.keys: list[str] = []
        self.pressed_at: list[int] = []
        self.step_observations: list[object] = []
        self.script_depth = 0
        self.rom = b""
        self._map_id = map_id
        self._pos = pos or PlaceInWorld(map_id=map_id, x=13, y=4)

    @property
    def memory(self) -> Memory:
        return self._memories[self._index]

    @property
    def frame(self) -> int:
        """当前帧号（0 起）。"""
        return self._index

    def press(self, key: str) -> None:
        """记录按键；只有 `a` 推进到下一帧，末帧原地不动。"""
        self.keys.append(key)
        self.pressed_at.append(self._index)
        if key == "a" and self._index < len(self._texts) - 1:
            self._index += 1

    def tick(self, frames: int) -> None:  # noqa: ARG002 —— 替身不随时间变化
        pass

    def read(self) -> ScreenText:
        return self._texts[self._index]

    def map_id(self) -> int:
        return self._map_id

    def pos(self) -> PlaceInWorld:
        return self._pos

    def facing(self) -> str:
        return ""

    def object_kind(self, x: int, y: int) -> str | None:  # noqa: ARG002
        return None


__all__ = ["PcDialogConsole"]
