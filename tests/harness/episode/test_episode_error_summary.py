"""Episode AgentError exits try an LLM summary, then mechanically settle as ERROR."""

from pathlib import Path

import pytest
from _harness_fixtures.harness import build_fake

from pokemon_agent.brain import Goal
from pokemon_agent.errors import BudgetExhausted, MaxRetriesExceeded
from pokemon_agent.harness.episode.episode_entry import run_episode
from pokemon_agent.schemas.harness import (
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
)
from pokemon_agent.schemas.harness.domain import EpisodeInput, Termination, TraceKind
from pokemon_agent.schemas.memory import TaskMemory


def _episode_input() -> EpisodeInput:
    return EpisodeInput(
        run_id="r1",
        run_goal="finish the run goal",
        episode_id="r1-ep1",
        goal=Goal(goal_id="g1", goal="finish this episode", success_criteria="done", max_steps=3),
    )


def _store_task(fake) -> None:
    task = TaskMemory(
        run_id="r1",
        episode_id="r1-ep1",
        task_id="g1-t1",
        task_goal_id="g1",
        goal="talk to the clerk",
        termination="goal_done",
        steps_used=2,
        total_acts=2,
        summary="talked to the clerk",
        quality_score=0.8,
        quality_rationale="clear evidence",
        facts=[],
        pointers=[],
        index={"headline": "clerk dialogue", "keys": [], "evidence": []},
    )
    fake.memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[FromHarnessToMemoryToolMemorizeRecord(kind="task", payload=task.model_dump())]
        )
    )


class _BrokenGraph:
    def __init__(self, failure: Exception) -> None:
        self.failure = failure

    def invoke(self, *_args, **_kwargs):
        raise self.failure


def test_episode_agent_error_summarizes_persisted_tasks_and_returns_error_output(
    tmp_path: Path,
) -> None:
    fake = build_fake(tmp_path)
    _store_task(fake)
    failure = BudgetExhausted("episode.plan_episode", reason="decompositions_exhausted")

    output = run_episode(fake.run_rt.episode, _BrokenGraph(failure), episode_input=_episode_input())

    assert output.termination is Termination.ERROR
    assert output.tasks_used == 1
    assert output.acts_used == 2
    assert output.reason == "原因"
    assert len(fake.memory.episodes) == 1
    assert fake.memory.episodes[0].termination == Termination.ERROR.value
    events = fake.trace.read_events({})
    assert any(event.kind == TraceKind.SUMMARIZE_EPISODE_CALL for event in events)
    assert any(event.kind == TraceKind.EPISODE_ERROR for event in events)


def test_episode_summary_failure_uses_mechanical_fallback_and_still_returns_error(
    tmp_path: Path,
) -> None:
    fake = build_fake(tmp_path)
    _store_task(fake)
    failure = BudgetExhausted("episode.plan_episode", reason="decompositions_exhausted")
    summary_failure = MaxRetriesExceeded(2, "bad summary", source="summarize_episode")

    class _FailingSummarizer:
        def summarize(self, _req):
            raise summary_failure

    fake.run_rt.episode.summarizer = _FailingSummarizer()

    output = run_episode(fake.run_rt.episode, _BrokenGraph(failure), episode_input=_episode_input())

    assert output.termination is Termination.ERROR
    assert output.tasks_used == 1
    assert fake.memory.episodes[0].summary_source == "mechanical"
    assert any(
        event.kind == TraceKind.EPISODE_SUMMARY_FALLBACK for event in fake.trace.read_events({})
    )
    assert any(event.kind == TraceKind.EPISODE_ERROR for event in fake.trace.read_events({}))


def test_unexpected_episode_graph_error_propagates(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    failure = RuntimeError("unexpected episode graph failure")

    with pytest.raises(RuntimeError, match="unexpected episode graph failure") as raised:
        run_episode(fake.run_rt.episode, _BrokenGraph(failure), episode_input=_episode_input())

    assert raised.value is failure
    assert fake.memory.episodes == []
