"""WorldPort 动作响应时间的最小契约。"""

from types import SimpleNamespace
from typing import Any

import pytest


def test_settle_false_step_executes_press_frames_without_waiting_for_stability() -> None:
    from pokemon_agent.world.pyboy_world import PRESS_FRAMES, PyBoyWorld

    world: Any = object.__new__(PyBoyWorld)
    ticks: list[int] = []
    presses: list[tuple[str, int]] = []
    world._pyboy = SimpleNamespace(button=lambda name, delay: presses.append((name, delay)))
    world._reset_done = True
    world._closed = False
    world._tick = ticks.append

    outcome = world.step([("a", 1)], settle=False)

    assert presses == [("a", PRESS_FRAMES)]
    assert ticks == [PRESS_FRAMES]
    assert outcome.settled is None
    assert outcome.waited_frames == 0


def test_each_consecutive_key_advances_press_frames_before_the_next_key() -> None:
    from pokemon_agent.world.pyboy_world import PRESS_FRAMES, PyBoyWorld

    world: Any = object.__new__(PyBoyWorld)
    events: list[tuple[str, str | int]] = []
    world._pyboy = SimpleNamespace(button=lambda name, delay: events.append(("button", name)))
    world._reset_done = True
    world._closed = False

    def tick(frames: int) -> None:
        events.append(("tick", frames))

    world._tick = tick

    outcome = world.step([("a", 1), ("b", 1)], settle=False)

    assert events == [
        ("button", "a"),
        ("tick", PRESS_FRAMES),
        ("button", "b"),
        ("tick", PRESS_FRAMES),
    ]
    assert outcome.settled is None
    assert outcome.waited_frames == 0


def test_settle_true_returns_combined_wait_result_for_every_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pokemon_agent.world.interface import TaskScene
    from pokemon_agent.world.pyboy_world import PRESS_FRAMES, PyBoyWorld
    from pokemon_agent.world.scripts import screen_wait

    world: Any = object.__new__(PyBoyWorld)
    events: list[tuple[str, str | int]] = []
    world._pyboy = SimpleNamespace(button=lambda name, delay: events.append(("button", name)))
    world._reset_done = True
    world._closed = False
    world._tick = lambda frames: events.append(("tick", frames))

    class _Adapter:
        def __init__(self, _world: Any) -> None:
            pass

        def scene(self) -> str:
            return "walk"

    waits = iter(
        [
            SimpleNamespace(settled=True, waited_frames=7),
            SimpleNamespace(settled=False, waited_frames=9),
        ]
    )
    observed: list[TaskScene | None] = []

    def wait(_console: Any, *, before_scene: TaskScene | None) -> Any:
        observed.append(before_scene)
        return next(waits)

    monkeypatch.setattr("pokemon_agent.world.scripts.console_adapter.WorldConsoleAdapter", _Adapter)
    monkeypatch.setattr(screen_wait, "wait_settled", wait)

    outcome = world.step([("a", 1), ("b", 1)])

    assert events == [
        ("button", "a"),
        ("tick", PRESS_FRAMES),
        ("button", "b"),
        ("tick", PRESS_FRAMES),
    ]
    assert observed == [TaskScene.WALK, TaskScene.WALK]
    assert outcome.settled is False
    assert outcome.waited_frames == 16
