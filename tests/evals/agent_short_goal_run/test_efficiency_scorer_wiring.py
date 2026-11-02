"""Independent Inspect scorers read real disk traces without starting a worker or model."""

import asyncio
import json
from argparse import Namespace
from types import SimpleNamespace

import pytest
from _efficiency_fixtures import action, example_sample, example_stream, frame
from inspect_ai._util.registry import registry_info
from inspect_ai.scorer import NOANSWER, Target
from inspect_ai.solver import TaskState
from inspect_ai.util import Store, store_as
from inspect_ai.util._store import init_subtask_store

import evals.agent_short_goal_run.solver.solver as solver_module
from evals.agent_short_goal_run.scorer.decision_scorer import decision_actions_scorer
from evals.agent_short_goal_run.scorer.duration_scorer import run_duration_scorer
from evals.agent_short_goal_run.scorer.stream import RunStream
from evals.agent_short_goal_run.scorer.task_scorer import e2e_scorer
from evals.agent_short_goal_run.solver.record import (
    AgentRunRecord,
    RunAttemptResult,
    TaskRunBundle,
)
from evals.agent_short_goal_run.task import agent_short_goal_run
from pokemon_agent.schemas.harness import TraceEvent


@pytest.fixture
def recorded_run(tmp_path, monkeypatch):
    init_subtask_store(Store())
    record = store_as(AgentRunRecord)
    record.run_id, record.work_dir = "run", str(tmp_path)
    root = tmp_path / "trace"
    root.mkdir()
    stream = example_stream(frame(), action(), frame(map_id=2))
    raw_events = []
    for index, item in enumerate(stream.events):
        raw = TraceEvent(
            uuid=item.uuid,
            seq=index,
            kind=item.kind,
            type=item.type,
            started_at=item.started_at,
            ended_at=item.ended_at,
            meta=item.meta.model_dump_json(),
            content=item.content.model_dump_json(),
        )
        raw_events.append(raw)
        (root / f"{raw.uuid}.json").write_text(raw.model_dump_json(), encoding="utf-8")
    monkeypatch.setattr(
        "evals.agent_short_goal_run.scorer.trace_adapter.load", lambda _: [example_sample()]
    )
    bundle = store_as(TaskRunBundle)
    bundle.sample_id, bundle.times = "goal", 3
    bundle.attempts = [
        RunAttemptResult(
            time_index=index,
            run_id="run",
            work_dir=str(tmp_path),
            trace_events=raw_events,
        )
        for index in range(1, 4)
    ]
    state = TaskState(
        model="none",
        sample_id="goal",
        epoch=2,
        input="",
        messages=[],
        metadata={
            "sample_id": "goal",
            "dataset_version": "test",
            "eval_sample": example_sample().model_dump(mode="json"),
            "times": 3,
        },
    )
    yield state, record, root


def test_independent_scorer_reads_trace_and_labels_success_without_running_success_scorer(
    recorded_run,
):
    state, _, _ = recorded_run

    result = asyncio.run(decision_actions_scorer("local", (3, 3))(state, Target("")))

    assert result.value == 1
    assert result.metadata["successful"] is True
    assert result.metadata["epoch"] == 2
    assert result.metadata["unit"] == "actions"


def test_incomplete_run_does_not_report_a_deceptively_short_duration(recorded_run):
    state, _, root = recorded_run
    for path in root.glob("*.json"):
        if json.loads(path.read_text())["kind"] == "run_end":
            path.unlink()

    result = asyncio.run(run_duration_scorer("local", (3, 3))(state, Target("")))

    assert result.value == NOANSWER


def test_invalid_worker_record_does_not_read_or_count_an_execution(recorded_run):
    state, record, _ = recorded_run
    record.invalid = "invalid initial state"

    result = asyncio.run(decision_actions_scorer("local", (3, 3))(state, Target("")))

    assert result.value == NOANSWER
    assert result.metadata["invalid"] is True


def test_task_defaults_to_one_end_to_end_scorer_without_a_model_grader(tmp_path, monkeypatch):
    monkeypatch.setattr("evals.agent_short_goal_run.task.load_env_file", lambda: None)

    task = agent_short_goal_run(samples=["knowledge_door_transition"], log_dir=str(tmp_path))

    assert [registry_info(item).name for item in task.scorer] == ["e2e_scorer"]
    assert task.epochs == 1


def test_task_times_sets_solver_repetitions_without_inspect_epochs(tmp_path, monkeypatch):
    monkeypatch.setattr("evals.agent_short_goal_run.task.load_env_file", lambda: None)

    task = agent_short_goal_run(
        samples=["knowledge_door_transition"], log_dir=str(tmp_path), times=3
    )

    assert task.epochs == 1
    assert task.metadata["times"] == 3
    assert task.metadata["times_parallelism"] == 3


def test_run_eval_starts_one_dataset_eval_and_keeps_solver_parallelism(monkeypatch, tmp_path):
    from evals.agent_short_goal_run import run_eval

    samples = [SimpleNamespace(sample_id="first"), SimpleNamespace(sample_id="second")]
    calls = []
    monkeypatch.setattr(
        run_eval,
        "_arguments",
        lambda _: Namespace(
            output=str(tmp_path),
            version="v20261101_short_frozen",
            split="val",
            samples=None,
            timeout=600,
            trace_backend="local",
            prompt_registry=None,
            times_parallelism=3,
            epoch=1,
        ),
    )
    monkeypatch.setattr(run_eval, "load_samples", lambda *_args, **_kwargs: samples)
    monkeypatch.setattr(run_eval, "_select", lambda available, _split, _ids: available)
    monkeypatch.setattr(
        run_eval,
        "inspect_eval",
        lambda _task, **kwargs: calls.append(kwargs),
    )

    run_eval.main([])

    assert len(calls) == 1
    assert calls[0]["epochs"] == 1
    assert calls[0]["max_samples"] == 1
    assert calls[0]["max_connections"] == 3
    assert calls[0]["task_args"]["samples"] == ["first", "second"]
    assert calls[0]["task_args"]["times"] == 3
    assert calls[0]["task_args"]["times_parallelism"] == 3


def test_e2e_scorer_consumes_all_times_from_memory_without_loading_trace(recorded_run, monkeypatch):
    state, record, _ = recorded_run
    monkeypatch.setattr(
        RunStream,
        "load",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("disk read")),
    )

    result = asyncio.run(e2e_scorer(stall_limits=(3, 3))(state, Target("")))

    assert result.metadata["times"] == 3
    assert len(result.metadata["attempts"]) == 3
    assert all(item["e2e_metrics"]["act_count"] == 1 for item in result.metadata["attempts"])
    assert result.metadata["attempts"][0]["e2e_metrics"]["success"] is True


def test_empty_in_memory_trace_does_not_turn_missing_measurements_into_zero(recorded_run):
    state, _, _ = recorded_run
    bundle = store_as(TaskRunBundle)
    for attempt in bundle.attempts:
        attempt.trace_events = []

    result = asyncio.run(e2e_scorer(stall_limits=(3, 3))(state, Target("")))

    assert result.value == NOANSWER
    first = result.metadata["attempts"][0]["e2e_metrics"]
    assert first["trace_available"] is False
    assert first["act_count"] is None
    assert first["total_tokens"] is None


def test_task_time_parallelism_is_limited_to_configured_concurrency(monkeypatch):
    active = 0
    maximum_active = 0

    async def collect_sample(state, *, semaphore, times, **_kwargs):
        nonlocal active, maximum_active

        async def run_time():
            nonlocal active, maximum_active
            async with semaphore:
                active += 1
                maximum_active = max(maximum_active, active)
                await asyncio.sleep(0.01)
                active -= 1

        await asyncio.gather(*(run_time() for _ in range(times)))
        return state

    monkeypatch.setattr(solver_module, "_solve_task", collect_sample)
    solve = solver_module.run_k_solver(
        report_dir="unused",
        run_config_path="unused",
        models={},
        timeout=10,
        times=3,
        times_parallelism=2,
    )

    def state(sample_id):
        return TaskState(
            model="none",
            sample_id=sample_id,
            epoch=1,
            input="",
            messages=[],
            metadata={"sample_id": sample_id},
        )

    asyncio.run(solve(state("first"), None))

    assert maximum_active == 2
