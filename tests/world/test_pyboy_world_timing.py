"""WorldPort 动作响应时间的最小契约。"""

from types import SimpleNamespace
from typing import Any

import pytest


def test_settle_false_step_executes_press_frames_without_waiting_for_stability() -> None:
    from pokemon_agent.world import StepOutcome
    from pokemon_agent.world.pyboy_world import PRESS_FRAMES, PyBoyWorld

    world: Any = object.__new__(PyBoyWorld)
    ticks: list[int] = []
    presses: list[tuple[str, int]] = []
    world._pyboy = SimpleNamespace(button=lambda name, delay: presses.append((name, delay)))
    world._reset_done = True
    world._closed = False
    world._tick = ticks.append

    outcome = world.step("a", settle=False)

    assert isinstance(outcome, StepOutcome)
    assert presses == [("a", PRESS_FRAMES)]
    assert ticks == [PRESS_FRAMES]
    assert outcome.settled is None
    assert outcome.waited_frames == 0


def test_settle_true_step_waits_for_single_key_and_returns_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pokemon_agent.world import StepOutcome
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

    observed: list[TaskScene | None] = []

    def wait(_console: Any, *, before_scene: TaskScene | None) -> Any:
        observed.append(before_scene)
        return SimpleNamespace(settled=True, waited_frames=7)

    monkeypatch.setattr("pokemon_agent.world.scripts.console_adapter.WorldConsoleAdapter", _Adapter)
    monkeypatch.setattr(screen_wait, "wait_settled", wait)

    outcome = world.step("a")

    assert isinstance(outcome, StepOutcome)
    assert events == [
        ("button", "a"),
        ("tick", PRESS_FRAMES),
    ]
    assert observed == [TaskScene.WALK]
    assert outcome.settled is True
    assert outcome.waited_frames == 7
