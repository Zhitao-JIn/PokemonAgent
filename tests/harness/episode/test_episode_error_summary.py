"""Episode AgentError exits try an LLM summary, then mechanically settle as ERROR."""

from pathlib import Path
from typing import Any

import pytest
from _harness_fixtures.harness import build_fake
from _harness_fixtures.memory import memory_node
from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from pokemon_agent.brain import Goal
from pokemon_agent.errors import BudgetExhausted, MaxRetriesExceeded
from pokemon_agent.harness.episode.episode_entry import run_episode
from pokemon_agent.harness.episode.episode_runtime import EpisodeRuntime
from pokemon_agent.harness.episode.episode_state import EpisodeRunState
from pokemon_agent.harness.episode.review_and_judge import review_and_judge
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolJudgeReq,
    FromHarnessToBrainToolJudgeResp,
    FromHarnessToBrainToolSummarizeReq,
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
    ModelCall,
)
from pokemon_agent.schemas.harness.domain import EpisodeInput, TaskOutput, Termination, TraceKind
from pokemon_agent.schemas.memory import EpisodeMemory, TaskMemory
from pokemon_agent.world import Facts, FrameObservation, TaskScene


def _episode_input() -> EpisodeInput:
    return EpisodeInput(
        run_id="r1",
        run_goal="finish the run goal",
        episode_id="r1-ep1",
        goal=Goal(goal_id="g1", goal="finish this episode", success_criteria="done", max_steps=3),
    )


def _store_task(fake: Any) -> TaskMemory:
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
        reason="",
        summary_source="llm",
    )
    fake.memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[FromHarnessToMemoryToolMemorizeRecord(kind="task", payload=task.model_dump())]
        )
    )
    return task


def _prior_episode() -> EpisodeMemory:
    return EpisodeMemory(
        run_id="other",
        run_goal="总目标",
        episode_id="prior",
        goal="前局",
        steps=2,
        summary="前局摘要",
        quality_score=0.5,
        quality_rationale="q",
        first_frame="data:image/png;base64,PRIOR",
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        episode_goal_id="",
        acts_used=0,
        termination="",
        reason="",
        summary_source="llm",
    )


def _carried(task: TaskMemory) -> TaskOutput:
    return TaskOutput(
        task_id=task.task_id,
        task_goal_id=task.task_goal_id,
        termination=Termination.GOAL_DONE,
        steps_used=task.steps_used,
        memory=task,
    )


class _BrokenGraph:
    def __init__(self, failure: Exception, task: TaskMemory | None = None) -> None:
        self.failure = failure
        self.task = task

    def stream(self, state, *_args, **_kwargs):
        if self.task is not None:
            yield state.model_copy(update={"pending_task": _carried(self.task)}).model_dump()
        raise self.failure

    def invoke(self, *_args, **_kwargs):
        raise self.failure


class _RecordingJudger:
    def __init__(self) -> None:
        self.requests: list[FromHarnessToBrainToolJudgeReq] = []

    def judge(self, req: FromHarnessToBrainToolJudgeReq) -> FromHarnessToBrainToolJudgeResp:
        self.requests.append(req)
        return FromHarnessToBrainToolJudgeResp(
            decision="continue",
            why="还需继续",
            calls=[ModelCall(payload={"started_at": 0.0, "ended_at": 0.0})],
        )


class _RecordingSummarizer:
    def __init__(self, delegate: Any) -> None:
        self.delegate = delegate
        self.requests: list[FromHarnessToBrainToolSummarizeReq] = []

    def summarize(self, req: FromHarnessToBrainToolSummarizeReq) -> Any:
        self.requests.append(req)
        return self.delegate.summarize(req)


def _judge_then_error_graph(
    task: TaskMemory, background: list[Any], failure: BudgetExhausted
) -> CompiledStateGraph:
    graph = StateGraph(EpisodeRunState, context_schema=EpisodeRuntime)

    def prepare(state: EpisodeRunState) -> dict[str, Any]:
        ep_ctx = state.ep_ctx.model_copy(
            update={
                "observation": FrameObservation(
                    facts=Facts(overlay="none"), step=2, scene=TaskScene.WALK
                ),
                "working_set": [task],
                "background": background,
                "background_loaded": True,
                "knowledge": ["episode retrieved knowledge"],
                "knowledge_loaded": True,
                "working_loaded": True,
            }
        )
        return {"step": 1, "total_acts": 2, "ep_ctx": ep_ctx, "task_outputs": [_carried(task)]}

    def fail(_state: EpisodeRunState) -> dict[str, Any]:
        raise failure

    graph.add_node("prepare", prepare)
    graph.add_node("judge", review_and_judge)
    graph.add_node("fail", fail)
    graph.set_entry_point("prepare")
    graph.add_edge("prepare", "judge")
    graph.add_edge("judge", "fail")
    graph.add_edge("fail", END)
    return graph.compile()


def test_episode_agent_error_summarizes_pending_output_and_carries_memory(
    tmp_path: Path,
) -> None:
    fake = build_fake(tmp_path)
    task = _store_task(fake)
    failure = BudgetExhausted("episode.plan_episode", reason="decompositions_exhausted")

    output = run_episode(
        fake.run_rt.episode, _BrokenGraph(failure, task), episode_input=_episode_input()
    )

    assert output.termination is Termination.ERROR
    assert output.memory is not None
    assert output.tasks_used == 1
    assert output.acts_used == 2
    assert output.reason == "原因"
    assert len(fake.memory.episodes) == 1
    assert fake.memory.episodes[0].termination == Termination.ERROR.value
    events = fake.trace.read_events({})
    assert any(event.kind == TraceKind.SUMMARIZE_EPISODE_CALL for event in events)
    assert any(event.kind == TraceKind.EPISODE_ERROR for event in events)


def test_episode_error_summary_reuses_last_judge_knowledge_and_background(
    tmp_path: Path,
) -> None:
    fake = build_fake(tmp_path)
    task = _store_task(fake)
    background = [memory_node(_prior_episode())]
    judger = _RecordingJudger()
    summarizer = _RecordingSummarizer(fake.run_rt.episode.summarizer)
    fake.run_rt.episode.judger = judger
    fake.run_rt.episode.summarizer = summarizer
    failure = BudgetExhausted("episode.plan_episode", reason="after_judge")

    output = run_episode(
        fake.run_rt.episode,
        _judge_then_error_graph(task, background, failure),
        episode_input=_episode_input(),
    )

    assert output.termination is Termination.ERROR
    assert output.memory is not None
    assert len(judger.requests) == len(summarizer.requests) == 1
    assert summarizer.requests[0].knowledge == judger.requests[0].knowledge
    assert summarizer.requests[0].episode_background == judger.requests[0].episode_background
    assert summarizer.requests[0].knowledge == "episode retrieved knowledge"
    assert summarizer.requests[0].episode_background == background


def test_episode_summary_failure_uses_mechanical_fallback_and_still_returns_error(
    tmp_path: Path,
) -> None:
    fake = build_fake(tmp_path)
    task = _store_task(fake)
    failure = BudgetExhausted("episode.plan_episode", reason="decompositions_exhausted")
    summary_failure = MaxRetriesExceeded(2, "bad summary", source="summarize_episode")

    class _FailingSummarizer:
        def summarize(self, _req):
            raise summary_failure

    fake.run_rt.episode.summarizer = _FailingSummarizer()

    output = run_episode(
        fake.run_rt.episode, _BrokenGraph(failure, task), episode_input=_episode_input()
    )

    assert output.termination is Termination.ERROR
    assert output.memory is not None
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
