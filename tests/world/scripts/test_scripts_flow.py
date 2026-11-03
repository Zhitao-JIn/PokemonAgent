"""流程类脚本单测（P4 第二批）：advance_dialog / wait_until_scene。

**对得上谁**：PLAN 附录 A #10（advance_dialog）与 #15（wait_until_scene）的单测列。
`DialogConsole` / `SceneConsole` 是脚本帧 / 场合序列的可编程替身。
"""

from __future__ import annotations

from typing import Any

import pytest

from pokemon_agent.world import PlaceInWorld, ScreenText
from pokemon_agent.world.scripts.flow import advance_dialog, wait_until_scene

MAP = 12


class _Mem:
    def __getitem__(self, addr: int) -> int:  # noqa: ARG002
        return 0


class DialogConsole:
    """按键脚本帧：第 n 次按键后屏幕 = script[n-1]（与 TalkConsole 同语义）。

    advance_dialog 从"对话进行中"被调用，故 script[0] 就是第一句对话。
    """

    def __init__(self, script: list[dict[str, Any]], *, map_id: int = MAP) -> None:
        self.step_observations = []
        self.script_depth = 0
        self._script = script
        self.presses = 0
        self._map_id = map_id
        self.x, self.y = 15, 8
        self._facing = "south"
        self.memory: Any = _Mem()
        self.rom = b""

    def press(self, key: str) -> None:
        self.presses += 1

    def tick(self, frames: int) -> None:  # noqa: ARG002
        pass

    def read(self) -> ScreenText:
        if self.presses > 0 and self._script:
            over = self._script[min(self.presses - 1, len(self._script) - 1)]
        else:
            over = {}
        return ScreenText(
            in_battle=over.get("in_battle", False),
            dialog_text=over.get("dialog_text", ""),
            options=over.get("options", []),
            has_cursor=over.get("has_cursor", False),
        )

    def map_id(self) -> int:
        return self._map_id

    def pos(self) -> PlaceInWorld:
        return PlaceInWorld(map_id=self._map_id, x=self.x, y=self.y)

    def facing(self) -> str:
        return self._facing

    def object_kind(self, x: int, y: int) -> str | None:  # noqa: ARG002
        return None

    def is_grass(self, x: int, y: int) -> bool:  # noqa: ARG002
        return False

    def is_npc(self, x: int, y: int) -> bool:  # noqa: ARG002
        return False

    def scene(self) -> str:
        text = self.read()
        if text.in_battle:
            return "battle"
        if text.dialog_text:
            return "dialog"
        return "walk"


class SceneConsole:
    """场合序列：每 tick 推进一步；`scene()` 取当前阶段（wait_until_scene 用）。"""

    def __init__(self, scenes: list[str], *, map_id: int = MAP) -> None:
        self.step_observations = []
        self.script_depth = 0
        self._scenes = scenes
        self._i = 0
        self.ticked_frames: list[int] = []
        self._map_id = map_id
        self.x, self.y = 15, 8
        self._facing = "south"
        self.memory: Any = _Mem()
        self.rom = b""

    def press(self, key: str) -> None:  # noqa: ARG002
        pass

    def tick(self, frames: int) -> None:
        self.ticked_frames.append(frames)
        if self._i < len(self._scenes):
            self._i += 1

    def read(self) -> ScreenText:
        return ScreenText()

    def map_id(self) -> int:
        return self._map_id

    def pos(self) -> PlaceInWorld:
        return PlaceInWorld(map_id=self._map_id, x=self.x, y=self.y)

    def facing(self) -> str:
        return self._facing

    def object_kind(self, x: int, y: int) -> str | None:  # noqa: ARG002
        return None

    def is_grass(self, x: int, y: int) -> bool:  # noqa: ARG002
        return False

    def is_npc(self, x: int, y: int) -> bool:  # noqa: ARG002
        return False

    def scene(self) -> str:
        return self._scenes[min(self._i, len(self._scenes) - 1)]


# ---- advance_dialog（附录 A #10）----


def test_advance_dialog_three_frames_to_end() -> None:
    """① 三框对话推进到底：dialog 收全、回野外 → ok。"""
    console = DialogConsole(
        [{"dialog_text": "第一句"}, {"dialog_text": "第二句"}, {"dialog_text": "第三句"}, {}]
    )
    res = advance_dialog(console, max_presses=30)
    assert res.ok and res.code == "ok"
    assert [observation.dialog_text for observation in res.observations] == [
        "第一句",
        "第二句",
        "第三句",
        "",
    ]
    assert "dialog" not in res.data


def test_advance_dialog_still_talking_within_budget() -> None:
    """② 预算内推不完 → still_talking。"""
    script = [{"dialog_text": f"句{i}"} for i in range(40)] + [{}]
    console = DialogConsole(script)
    res = advance_dialog(console, max_presses=30)
    assert not res.ok and res.code == "still_talking"


def test_advance_dialog_choice_freezes() -> None:
    """对话里嵌选项 → choice_presented 冻结（绝不代选），已收文本照带。"""
    console = DialogConsole(
        [
            {"dialog_text": "要去冒险吗?"},
            {"options": ["YES", "NO"], "has_cursor": True, "dialog_text": "要去冒险吗?"},
        ]
    )
    res = advance_dialog(console, max_presses=30)
    assert not res.ok and res.code == "choice_presented"
    assert res.data["choice"] == "YES / NO"
    assert res.observations[0].dialog_text == "要去冒险吗?"
    assert "dialog" not in res.data


def test_advance_dialog_observations_keep_same_frame_lines() -> None:
    """逐键观察保留同帧原始对话文字，终态载荷不另写对话字段。"""
    console = DialogConsole(
        [
            {"dialog_text": "第一行\n第二行"},
            {"dialog_text": "第三行"},
            {},
        ]
    )
    res = advance_dialog(console, max_presses=30)

    assert res.ok and res.code == "ok"
    assert [observation.dialog_text for observation in res.observations] == [
        "第一行\n第二行",
        "第三行",
        "",
    ]
    assert "dialog" not in res.data and "dialog" not in vars(res)


def test_advance_dialog_observations_keep_repeated_frames() -> None:
    """观察逐帧记录重复文字，不再用报告层的对话缓存去重。"""
    console = DialogConsole(
        [
            {"dialog_text": "同一句"},
            {"dialog_text": "同一句"},
            {"dialog_text": "新一句"},
            {},
        ]
    )
    res = advance_dialog(console, max_presses=30)

    assert [observation.dialog_text for observation in res.observations] == [
        "同一句",
        "同一句",
        "新一句",
        "",
    ]
    assert "dialog" not in vars(res)


# ---- wait_until_scene（附录 A #15）----


def test_wait_until_scene_records_a_read_only_endpoint_without_pressing_keys() -> None:
    """已稳定时立即成功，保留一条只读采样且不推进帧。"""
    console = SceneConsole(["walk", "walk"])
    res = wait_until_scene(console, timeout_s=5.0)

    assert res.ok
    assert res.data["waited_frames"] == 0
    assert res.data["scene"] == "walk"
    assert len(res.observations) == 1
    assert res.observations[0].settled
    assert "dialog" not in vars(res)


def test_wait_until_scene_succeeds_when_transition_changes_to_walk() -> None:
    """过渡场景结束到住宅 walk 后成功，无需预测最终场景。"""
    console = SceneConsole(["transition", "transition", "walk", "walk"])
    res = wait_until_scene(console, timeout_s=5.0)

    assert res.ok and res.code == "ok"
    assert res.data["scene"] == "walk"
    assert res.data["waited_frames"] > 0


def test_wait_until_scene_timeout() -> None:
    """预算耗尽时仍处于 transition 才返回 timeout。"""
    console = SceneConsole(["transition", "transition"])
    res = wait_until_scene(console, timeout_s=0.3)

    assert not res.ok and res.code == "timeout"
    assert res.data["scene"] == "transition"


def test_wait_until_scene_does_not_exceed_unaligned_frame_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The last poll is shortened when the remaining budget is below POLL_FRAMES."""
    from pokemon_agent.world.scripts import flow

    monkeypatch.setattr(flow, "POLL_FRAMES", 7)
    console = SceneConsole(["transition"])
    res = wait_until_scene(console, timeout_s=1)

    assert not res.ok and res.code == "timeout"
    assert sum(console.ticked_frames) == 60
    assert console.ticked_frames[-1] == 4
    assert res.data["waited_frames"] == sum(console.ticked_frames)
