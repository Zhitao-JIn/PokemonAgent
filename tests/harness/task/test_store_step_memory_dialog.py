"""动作记忆以状态中的前后 RAM 写入，脚本结局与逐键观察原样保留。"""

from __future__ import annotations

from typing import Any

import pytest
from _harness_fixtures.app_config import DEFAULT_APP_CONFIG, DEFAULT_PROMPT_REGISTRY
from _harness_fixtures.memlab import FakeMemlabMcpTool
from langgraph.runtime import Runtime
from pydantic import ValidationError

from pokemon_agent.brain import Action, Goal, ScriptCall
from pokemon_agent.direct.brain_tool import Reflector
from pokemon_agent.harness.task.perceive.close_step import close_step
from pokemon_agent.harness.task.perceive.sense import sense
from pokemon_agent.harness.task.perceive.store_step_episode_memory import (
    store_step_episode_memory,
)
from pokemon_agent.harness.task.task_runtime import TaskRuntime
from pokemon_agent.harness.task.task_state import TaskContext, TaskState
from pokemon_agent.mcpclient import MemlabTool
from pokemon_agent.mcpclient.memlab_events import event_to_act
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import FromHarnessToGameToolPerceiveTaskResp, TraceKind
from pokemon_agent.schemas.memory import ActMemory
from pokemon_agent.world import Facts, FrameObservation, PlaceInWorld, RamReadout, TaskScene


class _Trace:
    """记录型记账口。"""

    def __init__(self) -> None:
        self.events: list[Any] = []

    def append(self, req: Any) -> None:  # noqa: ANN401
        self.events.append(req)

    def read_events(self, meta: dict[str, Any] | None = None) -> list[Any]:
        raise AssertionError("写动作记忆不得读取 trace 账")


def _runtime(memory: FakeMemlabMcpTool, trace: _Trace) -> TaskRuntime:
    """只用到反射 / 记忆 / 记账三口的 runtime；其余 Port 传 None（dataclass 不校验）。"""
    return TaskRuntime(  # type: ignore[arg-type]
        memlab=MemlabTool(memory),
        prompt_renderer=PromptGateway(DEFAULT_PROMPT_REGISTRY),
        config=DEFAULT_APP_CONFIG,
        game=None,
        chooser=None,
        judger=None,
        reflector=Reflector(),
        task_summarizer=None,
        trace=trace,
    )


def _observation() -> FrameObservation:
    return FrameObservation(
        facts={"overlay": "none"},
        step=0,
        scene=TaskScene.WALK,
        place=PlaceInWorld(map_id=12, x=13, y=8),
    )


def _state(action: Action, report: dict[str, Any] | None) -> TaskState:
    obs = _observation()
    return TaskState(
        run_id="r",
        episode_id="ep",
        task_id="e1",
        goal=Goal(goal_id="t1", goal="走到商店", success_criteria="进店", max_steps=5),
        total_acts=0,
        action=action,
        last_report=report,
        last_outcome=ActMemory.CallToolResult.model_validate(report) if report else None,
        last_observations=[
            ActMemory.Observation.StepObs.model_validate(item)
            for item in (
                (report or {}).get("structuredContent", {}).get("data", {}).get("observations", [])
            )
        ],
        task_ctx=TaskContext(observation=obs),
        after_observation=obs,
    )


def _store(state: TaskState, memory: FakeMemlabMcpTool, trace: _Trace) -> dict[str, Any]:
    store_step_episode_memory(state, Runtime(context=_runtime(memory, trace)))
    assert len(memory.events) == 1
    return event_to_act(memory.events[0]).model_dump(mode="json")


def test_script_call_carries_observations_and_outcome_into_memory() -> None:
    memory, trace = FakeMemlabMcpTool(), _Trace()
    observation = {
        "step": 1,
        "place": {"map_id": 12, "x": 13, "y": 8},
        "facing": "north",
        "scene": "dialog",
        "overlay": "dialog",
        "dialog_text": "第二行",
        "ram": {"in_battle": False, "evaluation": None, "money": 3000, "bag": [], "party": []},
    }
    state = _state(
        Action(script=ScriptCall(name="advance_dialog", args={"max_presses": 10})),
        {
            "content": [{"type": "text", "text": "script result"}],
            "isError": False,
            "structuredContent": {
                "ok": True,
                "code": "ok",
                "data": {
                    "ok": True,
                    "code": "ok",
                    "summary": "对话推到底",
                    "observations": [observation],
                },
                "error": None,
            },
        },
    )

    payload = _store(state, memory, trace)

    assert payload["task_goal_id"] == state.goal.goal_id
    assert payload["outcome"]["content"] == [{"type": "text", "text": "script result"}]
    assert payload["outcome"]["structuredContent"]["data"]["summary"] == "对话推到底"
    assert len(payload["observations"]) == 1
    assert payload["observations"][0]["dialog_text"] == "第二行"
    assert payload["observations"][0]["ram"]["money"] == 3000
    assert "result" not in payload and "dialog" not in payload
    assert trace.events[0].entry.observations[0].dialog_text == "第二行"


def test_key_action_memory_has_no_script_outcome_or_observations() -> None:
    memory, trace = FakeMemlabMcpTool(), _Trace()
    state = _state(Action(key="up"), None)

    payload = _store(state, memory, trace)

    assert payload["observations"] == [] and payload["outcome"] is None


def test_stored_act_memory_keeps_identity_and_frame_values_from_the_reflect_request() -> None:
    memory, trace = FakeMemlabMcpTool(), _Trace()
    state = _state(Action(key="up"), None)
    runtime = _runtime(memory, trace)
    runtime.frame_before = (state.episode_id, 0, "before-frame")
    runtime.frame_after = (state.episode_id, 1, "after-frame")

    update = store_step_episode_memory(state, Runtime(context=runtime))

    (event,) = memory.events
    persisted = event_to_act(event)
    assert (persisted.run_id, persisted.episode_id, persisted.task_id, persisted.task_goal_id) == (
        state.run_id,
        state.episode_id,
        state.task_id,
        state.goal.goal_id,
    )
    assert persisted.step == event.seq == state.total_acts + state.step
    assert {"before_frame", "after_frame"}.isdisjoint(event.payload)
    assert persisted.before_frame is None and persisted.after_frame is None
    (carried,) = update["task_ctx"].working_set
    assert (carried.before_frame, carried.after_frame) == ("before-frame", "after-frame")


def test_memory_without_observations_or_outcome_is_rejected() -> None:
    memory, trace = FakeMemlabMcpTool(), _Trace()
    state = _state(Action(key="up"), None)
    payload = _store(state, memory, trace)
    payload.pop("observations")
    payload.pop("outcome")

    with pytest.raises(ValidationError):
        ActMemory.model_validate(payload)


def _ram(money: int) -> RamReadout:
    return RamReadout.model_validate(
        {
            "in_battle": False,
            "evaluation": None,
            "covered": True,
            "text_source": "decode",
            "menu": {"current_item": 0, "max_item": 0, "top_x": 0},
            "bag": [{"item_id": 20, "quantity": 1}],
            "party": [{"species": 153, "level": 5, "hp": 10, "max_hp": 20, "status": "ok"}],
            "money": money,
            "decoded": {"dialog_text": "", "options": [], "cursor": ""},
        }
    )


class _SensingGame:
    """一次确定性观察，可模拟 RAM 缺失。"""

    def __init__(self, ram: RamReadout | None) -> None:
        self.ram = ram

    def perceive_task(self) -> FromHarnessToGameToolPerceiveTaskResp:
        return FromHarnessToGameToolPerceiveTaskResp(
            observation=_observation(), frame_png="", ram=self.ram
        )


@pytest.mark.parametrize("present", [True, False])
def test_sense_and_close_keep_ram_with_its_observation(present: bool) -> None:
    trace = _Trace()
    state = _state(Action(key="up"), None)
    state.action = None
    state.task_ctx = state.task_ctx.model_copy(update={"ram": _ram(9999)})
    expected = _ram(3000) if present else None
    deps = _runtime(FakeMemlabMcpTool(), trace)
    deps.game = _SensingGame(expected)

    perceived = sense(state, Runtime(context=deps))
    settled = close_step(state.model_copy(update=perceived), Runtime(context=deps))

    assert perceived["after_ram"] == expected
    assert perceived["after_observation"].step == state.total_acts + state.step
    assert trace.events[0].kind == TraceKind.SENSE_FRAME and trace.events[0].ram == expected
    assert settled["task_ctx"].ram == expected
    assert settled["task_ctx"].observation == perceived["after_observation"]
    assert settled["after_ram"] is None and settled["after_observation"] is None


def test_memory_uses_state_ram_without_reading_trace() -> None:
    memory, trace = FakeMemlabMcpTool(), _Trace()
    state = _state(Action(key="up"), None)
    before = state.task_ctx.observation
    before.facts.facing = "north"
    before.facts.landmarks = [Facts.Landmark(kind="人", map_id=12, x=13, y=7)]
    state.task_ctx = state.task_ctx.model_copy(update={"ram": _ram(3000)})
    state.after_observation = before.model_copy(update={"step": 1})
    state.after_ram = _ram(2800)

    payload = _store(state, memory, trace)

    assert [event.kind for event in trace.events] == [TraceKind.WRITE_ACT_MEMORY]
    assert payload["before"]["ram"]["money"] == 3000
    assert payload["after"]["ram"]["money"] == 2800
    assert payload["before"]["ram"]["bag"] == [{"item_id": 20, "quantity": 1}]
    assert payload["before"]["facing_object"] == {
        "kind": "人",
        "place": {"map_id": 12, "x": 13, "y": 7},
    }
    assert payload["after"]["facing_object"] == payload["before"]["facing_object"]


@pytest.mark.parametrize(
    ("before_ram", "after_ram"), [(None, _ram(2800)), (_ram(3000), None), (None, None)]
)
def test_missing_ram_stays_empty_in_the_corresponding_snapshot(
    before_ram: RamReadout | None, after_ram: RamReadout | None
) -> None:
    memory, trace = FakeMemlabMcpTool(), _Trace()
    state = _state(Action(key="up"), None)
    state.task_ctx = state.task_ctx.model_copy(update={"ram": before_ram})
    state.after_ram = after_ram

    payload = _store(state, memory, trace)

    assert (payload["before"]["ram"] is None) == (before_ram is None)
    assert (payload["after"]["ram"] is None) == (after_ram is None)


def test_consecutive_steps_keep_ram_aligned_when_a_later_readout_is_missing() -> None:
    memory, trace = FakeMemlabMcpTool(), _Trace()
    deps = _runtime(memory, trace)
    game = _SensingGame(_ram(3000))
    deps.game = game
    runtime = Runtime(context=deps)
    state = _state(Action(key="up"), None)
    state.action = None

    state = state.model_copy(update=sense(state, runtime))
    state = state.model_copy(update=close_step(state, runtime))
    state.action = Action(key="up")
    state.step = 1
    game.ram = _ram(2800)
    state = state.model_copy(update=sense(state, runtime))
    store_step_episode_memory(state, runtime)
    state = state.model_copy(update=close_step(state, runtime))
    state.action = Action(key="up")
    state.step = 2
    game.ram = None
    state = state.model_copy(update=sense(state, runtime))
    store_step_episode_memory(state, runtime)

    first, second = (event_to_act(event).model_dump(mode="json") for event in memory.events)
    assert first["before"]["ram"]["money"] == 3000
    assert first["after"]["ram"]["money"] == 2800
    assert second["before"]["ram"]["money"] == 2800
    assert second["after"]["ram"] is None
