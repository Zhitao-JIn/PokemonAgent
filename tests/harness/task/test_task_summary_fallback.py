"""摘要模型失败时只从已落盘 act 记录生成机械兜底。"""

from pathlib import Path

import pytest
from _harness_fixtures.harness import build_fake

from pokemon_agent.brain import Goal
from pokemon_agent.direct.trace.parse import parse
from pokemon_agent.errors import BudgetExhausted, MaxRetriesExceeded
from pokemon_agent.harness.task import compile_task_graph
from pokemon_agent.harness.task.task_done.fallback import write_fallback_task_memory
from pokemon_agent.harness.task.task_entry import run_task
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
    ModelCall,
)
from pokemon_agent.schemas.harness.domain import TaskInput, Termination, TraceKind
from pokemon_agent.schemas.memory import ActMemory
from pokemon_agent.world import TaskScene


def _snapshot(step: int, scene: TaskScene) -> ActMemory.Observation:
    return ActMemory.Observation.model_validate(
        {
            "step": step,
            "scene": scene.value,
            "facts": {},
            "place": {"map_id": 1, "x": 2, "y": 3},
        }
    )


def _act() -> ActMemory:
    return ActMemory(
        before=_snapshot(10, TaskScene.WALK),
        action="up",
        after=_snapshot(11, TaskScene.SHOP),
        step=10,
        episode_id="e1",
        task_id="t1",
        observations=[],
        outcome=None,
        task_goal_id="",
        run_id="r1",
        before_frame=None,
        after_frame=None,
    )


def _input() -> TaskInput:
    return TaskInput(
        run_id="r1",
        episode_id="e1",
        goal=Goal(goal_id="g1", goal="到达城镇", success_criteria="换图", max_steps=3),
        task_id="t1",
        total_acts=10,
    )


def _save_act(memory, act: ActMemory) -> None:
    memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[FromHarnessToMemoryToolMemorizeRecord(kind="act", payload=act.model_dump())]
        )
    )


def test_fallback_reads_persisted_acts_and_writes_mechanical_memory(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    _save_act(fake.memory, _act())
    error = RuntimeError("summary error")

    write_fallback_task_memory(
        fake.run_rt.episode.task,
        _input(),
        stop_reason="summary retries exhausted",
        cause="summary_retries_exhausted",
        original_error=error,
    )

    memory = fake.memory.tasks[0]
    assert memory.summary_source == "mechanical"
    assert memory.quality_score == 0
    assert memory.termination == Termination.ERROR.value
    assert memory.pointers == ["10-11"]
    assert "摘要生成失败" in memory.summary
    assert "shop" in memory.summary
    assert fake.memory.index_requests[-1].scope == {"task_id": "t1"}
    fallback_event = next(
        event
        for event in fake.trace.read_events({})
        if event.kind == TraceKind.TASK_SUMMARY_FALLBACK
    )
    parsed = parse(fallback_event)
    assert parsed.content.act_count == 1
    assert parsed.content.write_result == "success"
    assert not hasattr(fake.run_rt.episode.task.task_summarizer, "calls")


def test_fallback_without_acts_writes_empty_source_and_no_pointers(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    error = RuntimeError("graph error")

    write_fallback_task_memory(
        fake.run_rt.episode.task,
        _input(),
        stop_reason="task graph error",
        cause="graph_error",
        original_error=error,
    )

    memory = fake.memory.tasks[0]
    assert memory.summary_source == "fallback_empty"
    assert memory.pointers == []
    assert memory.quality_score == 0
    assert memory.termination == Termination.ERROR.value


def test_fallback_does_not_call_model_or_world(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    calls = {"model": 0, "world": 0}

    def model_call(_req):
        calls["model"] += 1
        raise AssertionError("fallback called the model")

    def world_call(*_args, **_kwargs):
        calls["world"] += 1
        raise AssertionError("fallback called the world")

    fake.run_rt.episode.task.task_summarizer.summarize_task = model_call
    fake.run_rt.episode.task.game.perceive_task = world_call
    write_fallback_task_memory(
        fake.run_rt.episode.task,
        _input(),
        stop_reason="test stop",
        cause="graph_error",
        original_error=RuntimeError("graph error"),
    )

    assert calls == {"model": 0, "world": 0}


def test_fallback_write_failure_preserves_original_exception_and_traces_failure(
    tmp_path: Path,
) -> None:
    fake = build_fake(tmp_path)
    _save_act(fake.memory, _act())
    original = RuntimeError("original task failure")

    def fail_memorize(_req) -> None:
        raise OSError("disk unavailable")

    fake.memory.memorize = fail_memorize
    write_fallback_task_memory(
        fake.run_rt.episode.task,
        _input(),
        stop_reason="task graph error",
        cause="graph_error",
        original_error=original,
    )

    assert type(original) is RuntimeError
    assert "original task failure" in str(original)
    event = next(
        event
        for event in fake.trace.read_events({})
        if event.kind == TraceKind.TASK_SUMMARY_FALLBACK
    )
    content = parse(event).content
    assert content.write_result == "failure"
    assert content.failure_type == "OSError"
    assert content.act_count == 1
    assert content.summary_source == "mechanical"


def test_normal_summary_failure_uses_error_summary_then_mechanical_fallback(tmp_path: Path) -> None:
    fake = build_fake(tmp_path, task=lambda _asked: True)
    failure = MaxRetriesExceeded(
        1,
        "bad summary",
        [ModelCall(payload={"started_at": 0.0, "ended_at": 0.0})],
        source="summarize_task",
    )
    requests = []

    class _Summarizer:
        def summarize_task(self, req):
            requests.append(req)
            raise failure

    fake.run_rt.episode.task.task_summarizer = _Summarizer()
    output = run_task(fake.run_rt.episode.task, compile_task_graph(), task_input=_input())

    assert output.termination is Termination.ERROR
    assert len(requests) == 2
    assert requests[0].termination is Termination.GOAL_DONE
    assert requests[1].termination is Termination.ERROR
    assert "MaxRetriesExceeded" in requests[1].judge_reason
    assert fake.memory.tasks[0].summary_source == "mechanical"
    events = fake.trace.read_events({})
    assert sum(event.kind == TraceKind.SUMMARIZE_TASK_CALL for event in events) == 2
    assert any(event.kind == TraceKind.TASK_SUMMARY_FALLBACK for event in events)


def test_early_agent_error_writes_empty_fallback_and_returns_error_output(
    tmp_path: Path,
) -> None:
    fake = build_fake(tmp_path)
    failure = BudgetExhausted("task.plan_task", reason="budget_exhausted")

    class _BrokenGraph:
        def invoke(self, *_args, **_kwargs):
            raise failure

    output = run_task(fake.run_rt.episode.task, _BrokenGraph(), task_input=_input())

    assert output.termination is Termination.ERROR
    assert "BudgetExhausted" in output.judge_reason
    assert fake.memory.tasks[0].summary_source == "fallback_empty"
    events = fake.trace.read_events({})
    fallback_events = [event for event in events if event.kind == TraceKind.TASK_SUMMARY_FALLBACK]
    assert len(fallback_events) == 1
    assert parse(fallback_events[0]).content.cause == "graph_error"


def test_unexpected_task_graph_error_propagates_without_task_fallback(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    failure = RuntimeError("unexpected task graph failure")

    class _BrokenGraph:
        def invoke(self, *_args, **_kwargs):
            raise failure

    with pytest.raises(RuntimeError, match="unexpected task graph failure") as raised:
        run_task(fake.run_rt.episode.task, _BrokenGraph(), task_input=_input())

    assert raised.value is failure
    assert fake.memory.tasks == []
    assert not any(
        event.kind == TraceKind.TASK_SUMMARY_FALLBACK for event in fake.trace.read_events({})
    )
