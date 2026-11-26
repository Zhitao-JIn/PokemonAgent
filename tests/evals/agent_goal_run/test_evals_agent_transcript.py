"""S1b 的使用示范：类型化账本回放与 store 交接，不调用游戏或模型。"""

import asyncio
import json
import subprocess
from collections import Counter
from contextlib import contextmanager

import pytest
from _harness_fixtures.memlab import stub_eval_memlab
from inspect_ai.event import InfoEvent, ModelEvent, SpanBeginEvent, SpanEndEvent, ToolEvent
from inspect_ai.log._transcript import Transcript, init_transcript
from inspect_ai.model import ContentImage
from inspect_ai.scorer import Target
from inspect_ai.solver import TaskState
from inspect_ai.util import Store, store_as
from inspect_ai.util._store import init_subtask_store

from evals.agent_goal_run.scorer.stream import RunStream
from evals.agent_goal_run.scorer.task_scorer import e2e_scorer
from evals.agent_goal_run.solver.record import TaskRunBundle
from evals.agent_goal_run.solver.solver import run_one_solver
from evals.agent_goal_run.solver.transcript import replay_into_transcript
from pokemon_agent.direct.trace.content import EventMeta, ModelCallContent, OtherContent
from pokemon_agent.direct.trace.parse import ParsedEvent
from pokemon_agent.schemas.harness import TraceEvent
from tests._efficiency_fixtures import action, example_sample, example_stream, frame


@pytest.fixture
def transcript():
    current = Transcript()
    init_transcript(current)
    init_subtask_store(Store())
    yield current
    init_transcript(Transcript())
    init_subtask_store(Store())


def trace_event(index, kind, content=None):
    return ParsedEvent(
        uuid=f"trace-{index}",
        kind=kind,
        type="model_call" if kind == "choose_call" else "test",
        started_at=1000 + index,
        ended_at=1000.25 + index,
        meta=EventMeta(run_id="run", branch="restored", episode_id="episode", task_id="task"),
        content=content or OtherContent(value=kind),
    )


def test_replay_preserves_nested_spans_images_fields_and_original_times(transcript):
    image = "data:image/png;base64,aGVsbG8="
    call = ModelCallContent(
        prompt="choose",
        raw="right",
        images=[image],
        input_tokens=12,
        output_tokens=3,
        cached_tokens=4,
        reasoning_tokens=2,
        ok=False,
        error="provider failed",
        extra_field="preserved",
    )
    kinds = [
        "run_start",
        "episode_start",
        "task_start",
        "choose_call",
        "act_call",
        "read_task",
        "judge_verdict",
        "task_end",
        "task_error",
        "episode_end",
        "run_end",
    ]
    source = [
        trace_event(i, kind, call if kind == "choose_call" else None)
        for i, kind in enumerate(kinds)
    ]

    count = replay_into_transcript(RunStream(source), {"text_model": "actual-model"})

    events = list(transcript.events)
    assert count == len(events) == len(source) + 6
    assert len({event.uuid for event in events}) == count
    primary = [event for event in events if event.uuid in {s.uuid for s in source}]
    assert [e.uuid for e in primary] == [s.uuid for s in source]
    assert [e.timestamp.timestamp() for e in primary] == [s.started_at for s in source]
    begins = [e for e in events if isinstance(e, SpanBeginEvent)]
    ends = [e for e in events if isinstance(e, SpanEndEvent)]
    assert [e.type for e in begins] == ["run", "episode", "task"]
    assert [e.parent_id for e in begins] == [None, begins[0].id, begins[1].id]
    assert [e.id for e in ends] == [e.id for e in reversed(begins)]
    model = next(e for e in events if isinstance(e, ModelEvent))
    assert model.model == model.output.model == "actual-model"
    assert model.role == "choose_call" and model.error == "provider failed"
    assert isinstance(model.input[0].content[1], ContentImage)
    assert model.input[0].content[1].image == image
    assert model.call.request["content"]["images"] == [image]
    assert model.call.request["content"]["extra_field"] == "preserved"
    assert model.call.request["meta"]["branch"] == "restored"
    assert model.output.usage.input_tokens_cache_read == 4
    assert model.output.usage.reasoning_tokens == 2
    assert model.completed.timestamp() == source[3].ended_at and model.working_time == 0.25
    assert [e.function for e in events if isinstance(e, ToolEvent)] == ["act_call", "read_task"]
    assert all(e.metadata["trace_uuid"] in {s.uuid for s in source} for e in events)


def test_unmatched_error_does_not_close_parent_and_unfinished_spans_close_at_trace_end(transcript):
    source = [
        trace_event(0, "run_start"),
        trace_event(1, "task_error"),
        trace_event(2, "episode_start"),
        trace_event(3, "judge_verdict"),
    ]

    replay_into_transcript(RunStream(source), {})

    ends = [e for e in transcript.events if isinstance(e, SpanEndEvent)]
    assert [e.id for e in ends] == ["trace-2", "trace-0"]
    assert all(e.timestamp.timestamp() == source[-1].ended_at for e in ends)


def test_all_model_calls_keep_complete_requests_beyond_inspect_default_limit(transcript):
    source = [
        trace_event(i, "choose_call", ModelCallContent(prompt="hello", raw="ok")) for i in range(30)
    ]

    replay_into_transcript(RunStream(source), {})

    assert all(e.call is not None and e.model == "choose_call" for e in transcript.events)
    assert transcript._log_model_api is None
    with pytest.raises(ValueError, match="Duplicate event uuid"):
        replay_into_transcript(RunStream(source), {})


@pytest.mark.parametrize("mode", ["enabled", "disabled", "invalid", "timeout"])
def test_solver_returns_time_bundle_for_in_memory_scoring(tmp_path, monkeypatch, transcript, mode):
    sample_id = "knowledge_door_transition"
    work = tmp_path / "runs" / f"{sample_id}#t1"
    work.mkdir(parents=True)
    (work / "trace").mkdir()
    (work / "run.json").write_text(
        json.dumps(
            {
                "run_id": "custom-run",
                "invalid": "bad archive" if mode == "invalid" else "",
                "error": "",
            }
        ),
        encoding="utf-8",
    )
    (work / "run_result.json").write_text('{"termination":"success"}', encoding="utf-8")
    reads = []
    service_events = []
    service_urls = {
        "MCP_WORLD_SERVER_URL": "http://world.fake",
        "MCP_MEMORY_SERVER_URL": "http://memory.fake",
    }

    @contextmanager
    def fake_services(**options):
        service_events.append(("enter", options))
        try:
            yield service_urls
        finally:
            service_events.append(("exit",))

    @contextmanager
    def fake_memory(_options):
        yield {
            "MCP_MEMORY_SERVER_URL": service_urls["MCP_MEMORY_SERVER_URL"],
            "memory_space": "test-space",
        }

    @contextmanager
    def fake_shared_memory():
        yield (service_urls["MCP_MEMORY_SERVER_URL"], "fake-secret")

    def subprocess_run(*args, **kwargs):
        if args[0][0] == "taskkill":
            return None
        assert all(kwargs["env"][key] == value for key, value in service_urls.items())
        if mode == "timeout":
            raise subprocess.TimeoutExpired("run-one", 1)

    scoring_sample = example_sample().model_copy(update={"sample_id": sample_id})
    event_run_id = f"eval-{sample_id}#t1" if mode == "timeout" else "custom-run"
    source = example_stream(frame(), action(), frame(map_id=2))
    raw_events = [
        TraceEvent(
            uuid=f"{event_run_id}-{index}",
            seq=index,
            kind=item.kind,
            type=item.type,
            started_at=item.started_at,
            ended_at=item.ended_at,
            meta=item.meta.model_copy(
                update={"run_id": event_run_id, "branch": "main"}
            ).model_dump_json(),
            content=item.content.model_dump_json(),
        )
        for index, item in enumerate(source.events)
    ]

    def read_events(root, run_id, branch=None, backend="local"):
        reads.append((root, run_id, branch, backend))
        return raw_events

    stub_eval_memlab(monkeypatch)
    monkeypatch.setattr("evals.agent_goal_run.solver.run_process.eval_services", fake_services)
    monkeypatch.setattr(
        "evals.agent_goal_run.solver.solver.shared_memory_service",
        fake_shared_memory,
    )
    monkeypatch.setattr(
        "evals.agent_goal_run.solver.run_process.eval_memory_space",
        fake_memory,
    )
    monkeypatch.setattr(subprocess, "run", subprocess_run)
    monkeypatch.setattr(RunStream, "read_trace_events", read_events)
    monkeypatch.setattr(
        RunStream,
        "load",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("scorer read trace files")),
    )
    state = TaskState(
        model="none",
        sample_id=sample_id,
        epoch=1,
        input="run",
        messages=[],
        metadata={
            "sample_id": sample_id,
            "dataset_version": "v20261021_retest5",
            "eval_sample": scoring_sample.model_dump(mode="json"),
            "times": 1,
        },
    )
    run_config_path = tmp_path / "run_config.json"
    run_config_path.write_text("{}", encoding="utf-8")
    solve = run_one_solver(
        report_dir=str(tmp_path),
        run_config_path=str(run_config_path),
        models={},
        timeout=1,
        transcript=mode != "disabled",
        trace_backend="langfuse",
        version="v20261021_retest5",
    )

    asyncio.run(solve(state, None))
    assert service_events == [
        (
            "enter",
            {
                "world": True,
                "memory": False,
                "export_env": False,
            },
        ),
        ("exit",),
    ]
    bundle = store_as(TaskRunBundle)
    score = asyncio.run(e2e_scorer(stall_limits=(3, 3))(state, Target("")))

    assert bundle.sample_id == sample_id
    assert bundle.times == 1
    assert len(bundle.attempts) == 1
    attempt = bundle.attempts[0]
    assert attempt.work_dir == str(work)
    assert attempt.run_result == '{"termination":"success"}'
    expected_status = "timeout" if mode == "timeout" else "invalid" if mode == "invalid" else "ok"
    assert json.loads(state.output.completion)[0]["status"] == (
        "timeout" if mode == "timeout" else "invalid" if mode == "invalid" else "collected"
    )
    assert score.metadata["attempts"][0]["run_id"] == event_run_id
    assert score.metadata["attempts"][0]["e2e_metrics"]["run_status"] == expected_status
    if mode in {"enabled", "disabled"}:
        assert attempt.run_id == event_run_id
        assert len(attempt.trace_events) == len(raw_events)
        assert reads == [(work / "trace", event_run_id, "main", "langfuse")]
        assert score.value == "C"
    else:
        assert attempt.invalid
        assert score.value == ("I" if mode == "timeout" else "N")
        assert any(
            isinstance(e, InfoEvent) and e.source == "agent_goal_run" for e in transcript.events
        )


def test_replay_covers_historical_tools_and_preserves_their_json(transcript):
    kinds = [
        "press_key",
        "run_macro",
        "get_action_space",
        "read_episode",
        "write_task",
        "sense_frame",
    ]

    replay_into_transcript(RunStream([trace_event(i, kind) for i, kind in enumerate(kinds)]), {})

    assert Counter(type(e).__name__ for e in transcript.events) == {"ToolEvent": 5, "InfoEvent": 1}
    assert json.loads(transcript.events[0].result) == {"value": "press_key"}
