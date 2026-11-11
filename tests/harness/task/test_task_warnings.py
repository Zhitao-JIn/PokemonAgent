"""Task 层选择截断与脚本观察未稳定 warning 的外部行为。"""

from types import SimpleNamespace
from typing import Any

from _harness_fixtures.app_config import app_config
from langgraph.runtime import Runtime

from pokemon_agent.brain import Action, ActionSegment, Goal, ScriptCall
from pokemon_agent.harness.task.act.act import act
from pokemon_agent.harness.task.plan_task import plan_task
from pokemon_agent.harness.task.task_state import TaskContext, TaskState
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceResp,
    FromHarnessToGameToolExecuteResp,
    ModelCall,
    TraceKind,
)
from pokemon_agent.world import ActionSpace, FrameObservation, TaskScene


class _Trace:
    def __init__(self) -> None:
        self.events: list[Any] = []

    def append(self, req: Any) -> None:
        self.events.append(req)


class _Chooser:
    def choose(self, _req: Any) -> FromHarnessToBrainToolChooseOnceResp:
        return FromHarnessToBrainToolChooseOnceResp(
            action=Action(
                sequence=[ActionSegment(name="up", times=2), ActionSegment(name="a", times=3)]
            ),
            calls=[
                ModelCall(
                    payload={"ok": "true", "prompt": "choose", "started_at": 0.0, "ended_at": 0.0}
                )
            ],
        )


class _Game:
    def __init__(self, report: dict[str, Any], settled: bool | None) -> None:
        self.report = report
        self.settled = settled

    def execute(self, _req: Any) -> FromHarnessToGameToolExecuteResp:
        return FromHarnessToGameToolExecuteResp(settled=self.settled, report=self.report)


def _state(action: Action | None = None) -> TaskState:
    return TaskState(
        run_id="run",
        episode_id="episode",
        task_id="task",
        goal=Goal(goal_id="task", goal="goal", success_criteria="done", max_steps=4),
        total_acts=0,
        action=action,
        task_ctx=TaskContext(
            observation=FrameObservation(facts={"overlay": "none"}, step=0, scene=TaskScene.WALK),
            action_space=ActionSpace(names=["up", "a"]),
        ),
    )


def test_plan_task_records_truncated_sequence_and_keeps_first_key_behavior() -> None:
    state = _state()
    trace = _Trace()
    runtime = Runtime(context=SimpleNamespace(chooser=_Chooser(), trace=trace, config=app_config()))

    update = plan_task(state, runtime)

    assert update["action"].sequence == [ActionSegment(name="up", times=1)]
    warning = next(event for event in trace.events if event.kind == TraceKind.WARNING)
    assert warning.warning_code == "choose_sequence_truncated"
    assert warning.warning_detail == "segments=2 times=2"


def test_script_action_records_unsettled_observation_steps_and_preserves_state_update() -> None:
    report = {
        "content": [{"type": "text", "text": "script result"}],
        "isError": False,
        "structuredContent": {
            "ok": True,
            "code": "ok",
            "data": {
                "ok": True,
                "code": "ok",
                "summary": "script completed",
                "observations": [
                    {
                        "step": 3,
                        "place": {"map_id": 12, "x": 1, "y": 2},
                        "facing": "north",
                        "scene": "dialog",
                        "overlay": "dialog",
                        "settled": False,
                    },
                    {
                        "step": 4,
                        "place": {"map_id": 12, "x": 1, "y": 3},
                        "facing": "north",
                        "scene": "dialog",
                        "overlay": "dialog",
                        "settled": True,
                    },
                ],
            },
            "error": None,
        },
    }
    state = _state(Action(script=ScriptCall(name="advance_dialog", args={"max_presses": 2})))
    trace = _Trace()
    runtime = Runtime(
        context=SimpleNamespace(game=_Game(report, settled=None), trace=trace, presses=0)
    )

    update = act(state, runtime)

    assert update["step"] == 1
    assert update["last_observations"][0].settled is False
    assert [event.kind for event in trace.events] == [TraceKind.ACT_CALL, TraceKind.WARNING]
    warning = trace.events[-1]
    assert warning.warning_code == "observation_unsettled"
    assert warning.warning_detail == "3"
    assert runtime.context.presses == 1


def test_key_action_increments_the_task_press_counter() -> None:
    state = _state(Action(sequence=[ActionSegment(name="up", times=1)]))
    trace = _Trace()
    runtime = Runtime(context=SimpleNamespace(game=_Game({}, settled=True), trace=trace, presses=0))

    update = act(state, runtime)

    assert update["step"] == 1
    assert runtime.context.presses == 1


def test_unsettled_key_action_records_the_loop_step_warning() -> None:
    state = _state(Action(sequence=[ActionSegment(name="up", times=1)]))
    state.step = 2
    trace = _Trace()
    runtime = Runtime(
        context=SimpleNamespace(game=_Game({}, settled=False), trace=trace, presses=0)
    )

    update = act(state, runtime)

    assert update["step"] == 3
    assert [event.kind for event in trace.events] == [TraceKind.ACT_CALL, TraceKind.WARNING]
    warning = trace.events[-1]
    assert warning.warning_code == "key_unsettled"
    assert warning.warning_detail == "3"
    assert warning.meta == trace.events[0].meta
