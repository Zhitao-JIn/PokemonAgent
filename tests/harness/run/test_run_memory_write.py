"""run 收尾链的用法：终态蒸馏、耗尽空章与幂等落库。"""

from pathlib import Path
from types import SimpleNamespace

import pytest
from _harness_fixtures.app_config import (
    DEFAULT_APP_CONFIG,
    DEFAULT_PROMPT_REGISTRY,
    call_policy,
    reconfigure,
)
from _harness_fixtures.brain import _Brain
from _harness_fixtures.harness import GOAL, build_fake
from _harness_fixtures.memory import FixtureMemlabTool, _Memory
from langgraph.runtime import Runtime

from pokemon_agent.brain import Goal
from pokemon_agent.direct.brain_tool import RunSummarizer
from pokemon_agent.direct.trace import TraceTool, parse
from pokemon_agent.direct.trace.content import WriteRunMemoryContent
from pokemon_agent.errors import BudgetExhausted, MaxRetriesExceeded
from pokemon_agent.harness.run.run_graph import compile_run_graph
from pokemon_agent.harness.run.run_state import PlanContext, RunState
from pokemon_agent.harness.run.store_run_memory import store_run_memory
from pokemon_agent.harness.run.summarize_run import summarize_run
from pokemon_agent.harness.run.summarize_run.fallback import write_fallback_run_memory
from pokemon_agent.mcpclient import McpToolError
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import ModelCall
from pokemon_agent.schemas.harness.domain import EpisodeOutput, Termination
from pokemon_agent.schemas.memory import EpisodeMemory


def _episode_memories() -> list[EpisodeMemory]:
    return [
        EpisodeMemory(
            run_id="r1",
            run_goal="总目标",
            episode_id="r1-ep1",
            goal="局目标",
            steps=1,
            acts_used=4,
            termination="goal_done",
            summary="素材。",
            markdown="素材。",
            quality_score=0.5,
            quality_rationale="q",
            pointers=[],
            index={"headline": "", "keys": [], "evidence": []},
            episode_goal_id="",
            reason="",
            summary_source="llm",
        ),
        EpisodeMemory(
            run_id="r1",
            run_goal="总目标",
            episode_id="r1-ep2",
            goal="局目标二",
            steps=2,
            acts_used=7,
            termination="error",
            summary="",
            markdown="",
            quality_score=0.0,
            quality_rationale="异常空章",
            pointers=[],
            index={"headline": "", "keys": [], "evidence": []},
            episode_goal_id="",
            reason="",
            summary_source="llm",
        ),
    ]


def _state() -> RunState:
    outputs = [
        EpisodeOutput(
            episode_id="r1-ep1",
            episode_goal_id="g1",
            termination=Termination.GOAL_DONE,
            tasks_used=1,
            acts_used=4,
        ),
        EpisodeOutput(
            episode_id="r1-ep2",
            episode_goal_id="g2",
            termination=Termination.STALLED,
            tasks_used=2,
            acts_used=7,
        ),
    ]
    return RunState(
        run_id="r1",
        run_goal=Goal(goal="总目标", success_criteria="c"),
        goals=[],
        step=2,
        episode_outputs=outputs,
        plan_ctx=PlanContext(working_set=_episode_memories()),
        termination=Termination.STALLED,
    )


def _runtime(tmp_path: Path, summarizer: object, *, with_memory: bool = True) -> Runtime:
    memory = _Memory()
    if with_memory:
        memory.episodes.extend(_episode_memories())
    return Runtime(
        context=SimpleNamespace(
            prompt_renderer=PromptGateway(DEFAULT_PROMPT_REGISTRY),
            run_summarizer=summarizer,
            config=DEFAULT_APP_CONFIG,
            memory=memory,
            memlab=FixtureMemlabTool(memory),
            trace=TraceTool.build(run_id="r1", trace_root=tmp_path),
        )
    )


def _summarizer() -> RunSummarizer:
    return RunSummarizer(
        _Brain(lambda n: True, lambda n: True, lambda n: True, 1),
        policy=call_policy(),
        prompt_gateway=PromptGateway(DEFAULT_PROMPT_REGISTRY),
    )


def test_every_edge_into_run_done_goes_through_the_run_summary_cells() -> None:
    graph = compile_run_graph().get_graph()

    incoming = [edge for edge in graph.edges if edge.target == "run_done"]

    assert incoming
    assert {edge.source for edge in incoming} == {"store_run_memory"}
    assert any(
        edge.source == "summarize_run" and edge.target == "store_run_memory" for edge in graph.edges
    )


def test_store_run_memory_replaces_a_note_at_the_same_scope(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path, _summarizer())
    state = _state()
    state = state.model_copy(update=summarize_run(state, runtime))

    store_run_memory(state, runtime)
    changed = state.model_copy(
        update={"run_memory": state.run_memory.model_copy(update={"summary": "替换"})}
    )
    store_run_memory(changed, runtime)

    assert len(runtime.context.memory.runs) == 1
    [note] = runtime.context.memlab.remote.notes.values()
    assert "替换" in note.text
    assert [event.kind for event in runtime.context.trace.read_events({})].count(
        "write_run_memory"
    ) == 2


@pytest.mark.parametrize("failure", ["retries", "budget", "empty", "blank"])
def test_run_summary_failure_persists_mechanical_memory(tmp_path: Path, failure: str) -> None:
    calls = [
        ModelCall(
            payload={"ok": False, "started_at": 0.0, "ended_at": 0.0},
            error_kind="ParseFailure",
            error="bad",
        )
    ]
    error = (
        MaxRetriesExceeded(1, "bad", calls, source="summarize_run")
        if failure == "retries"
        else BudgetExhausted("summarize_run", calls)
    )

    class FailingSummarizer:
        def summarize_run(self, req):
            raise error

    runtime = _runtime(tmp_path, FailingSummarizer(), with_memory=failure not in {"empty"})
    if failure == "blank":
        for episode in runtime.context.memory.episodes:
            episode.summary = ""
            episode.markdown = ""
    state = _state()
    if failure == "empty":
        state = state.model_copy(update={"plan_ctx": PlanContext(), "episode_outputs": []})
    elif failure == "blank":
        state = state.model_copy(
            update={"plan_ctx": PlanContext(working_set=runtime.context.memory.episodes)}
        )
    if failure in {"empty", "blank"}:
        memory = summarize_run(state, runtime)["run_memory"]
    else:
        with pytest.raises(type(error)) as raised:
            summarize_run(state, runtime)
        assert raised.value is error
        memory = runtime.context.memory.runs[0]
    events = runtime.context.trace.read_events({})

    assert memory.summary_source == ("fallback_empty" if failure == "empty" else "mechanical")
    assert "摘要生成失败" in memory.summary
    assert memory.quality_score == 0.0
    assert memory.episodes == (0 if failure == "empty" else 2)
    assert memory.succeeded == (0 if failure == "empty" else 1)
    assert memory.acts_used == (0 if failure == "empty" else 11)
    assert memory.pointers == ([] if failure == "empty" else ["r1-ep1", "r1-ep2"])
    assert "摘要生成失败" in memory.index.headline
    assert any(event.kind == "call_exhausted" for event in events)
    assert any(event.kind == "summarize_run_call" for event in events) == (
        failure not in {"empty", "blank"}
    )
    fallback = parse(next(event for event in events if event.kind == "run_summary_fallback"))
    assert fallback.content.write_result == "success"


def test_run_fallback_replaces_the_same_scope(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path, _summarizer())
    runtime.context.memory.episodes.clear()
    state = _state()

    first = write_fallback_run_memory(runtime.context, state, cause="no_material")
    second = write_fallback_run_memory(runtime.context, state, cause="no_material")

    assert len(runtime.context.memory.runs) == 1
    assert second.model_dump() == first.model_dump()
    events = [parse(event) for event in runtime.context.trace.read_events({})]
    fallbacks = [event for event in events if event.kind == "run_summary_fallback"]
    assert fallbacks[-1].content.write_result == "success"


def test_run_summary_with_no_plan_context_uses_empty_material_fallback(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path, _summarizer(), with_memory=False)
    state = _state().model_copy(update={"plan_ctx": None, "episode_outputs": []})

    memory = summarize_run(state, runtime)["run_memory"]

    assert memory.summary_source == "fallback_empty"
    assert not any(
        event.kind == "summarize_run_call" for event in runtime.context.trace.read_events({})
    )


def test_run_summary_without_plan_context_falls_back_to_episode_outputs(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path, _summarizer(), with_memory=False)
    state = _state().model_copy(update={"plan_ctx": None})

    memory = summarize_run(state, runtime)["run_memory"]

    assert memory.summary_source == "mechanical"
    assert memory.episodes == 2


def test_run_fallback_does_not_call_model_or_world(tmp_path: Path) -> None:
    runtime = _runtime(tmp_path, _summarizer())
    calls = {"model": 0, "world": 0}

    class ForbiddenCalls:
        def __getattr__(self, _name):
            calls["model"] += 1
            raise AssertionError("fallback called model")

    class ForbiddenWorld:
        def __getattr__(self, _name):
            calls["world"] += 1
            raise AssertionError("fallback called world")

    runtime.context.run_summarizer = ForbiddenCalls()
    runtime.context.game = ForbiddenWorld()
    write_fallback_run_memory(runtime.context, _state(), cause="no_material")

    assert calls == {"model": 0, "world": 0}


def test_run_fallback_write_failure_preserves_summary_error_and_traces_failure(
    tmp_path: Path,
) -> None:
    calls = [
        ModelCall(
            payload={"ok": False, "started_at": 0.0, "ended_at": 0.0},
            error_kind="ParseFailure",
            error="bad",
        )
    ]
    original = MaxRetriesExceeded(1, "bad", calls, source="summarize_run")

    class FailingSummarizer:
        def summarize_run(self, req):
            raise original

    runtime = _runtime(tmp_path, FailingSummarizer())

    def fail_write(_req):
        raise McpToolError("memory unavailable")

    runtime.context.memlab.units_note = fail_write

    with pytest.raises(MaxRetriesExceeded) as raised:
        summarize_run(_state(), runtime)

    assert raised.value is original
    fallback = parse(
        next(
            event
            for event in runtime.context.trace.read_events({})
            if event.kind == "run_summary_fallback"
        )
    )
    assert fallback.content.write_result == "failure"
    assert fallback.content.failure_type == "McpToolError"


def test_run_summary_writes_run_memory_with_source_chapter_stamped_by_harness(
    tmp_path: Path,
) -> None:
    state = _state()
    runtime = _runtime(tmp_path, _summarizer())

    memory = summarize_run(state, runtime)["run_memory"]

    assert memory.run_id == state.run_id
    assert memory.campaign_id == "default"
    assert memory.run_goal == state.run_goal.goal
    assert (memory.episodes, memory.succeeded, memory.acts_used) == (2, 1, 11)
    assert memory.termination == "stalled"
    assert not memory.success
    assert memory.summary == "run summary"
    assert memory.summary_source == "llm"


@pytest.mark.parametrize("actions_exhausted", [False, True])
def test_run_summary_cells_run_after_done_in_a_full_graph_run(
    tmp_path: Path, actions_exhausted: bool
) -> None:
    fake = build_fake(tmp_path)
    if actions_exhausted:
        reconfigure(fake.run_rt, budget={"max_total_actions": 0})

    if actions_exhausted:
        with pytest.raises(BudgetExhausted, match="actions_exhausted"):
            fake.harness.run("r1", [GOAL], campaign_id="c1")
    else:
        fake.harness.run("r1", [GOAL], campaign_id="c1")
    events = fake.trace.read_events({})

    assert len(fake.memory.runs) == 1
    assert fake.memory.runs[0].campaign_id == "c1"
    assert sum(event.kind == "write_run_memory" for event in events) == 1
    assert events[-1].kind == ("run_error" if actions_exhausted else "run_end")
    assert any(event.kind == "read_selection" for event in events) == (not actions_exhausted)
    if actions_exhausted:
        assert fake.memory.runs[0].termination == Termination.ERROR.value
        assert any(event.kind == "run_summary_fallback" for event in events)
        assert "摘要生成失败" in fake.memory.runs[0].summary
    else:
        assert fake.memory.runs[0].summary == "run summary"
    write = next(event for event in events if event.kind == "write_run_memory")
    parsed = parse(write)
    assert isinstance(parsed.content, WriteRunMemoryContent)
    assert parsed.content.summary == fake.memory.runs[0].summary
