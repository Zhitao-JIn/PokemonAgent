"""Task error summaries reuse the context emitted by the task judge."""

from pathlib import Path
from typing import Any

from _harness_fixtures.harness import build_fake
from _harness_fixtures.memory import memory_node
from langgraph.graph import END, StateGraph
from langgraph.graph.state import CompiledStateGraph

from pokemon_agent.brain import Goal
from pokemon_agent.errors import BudgetExhausted
from pokemon_agent.harness.task.review_and_judge import review_and_judge
from pokemon_agent.harness.task.task_entry import run_task
from pokemon_agent.harness.task.task_runtime import TaskRuntime
from pokemon_agent.harness.task.task_state import TaskState
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolJudgeReq,
    FromHarnessToBrainToolJudgeResp,
    FromHarnessToBrainToolSummarizeTaskReq,
    FromHarnessToMemoryToolMemorizeRecord,
    FromHarnessToMemoryToolMemorizeReq,
    ModelCall,
)
from pokemon_agent.schemas.harness.domain import TaskInput, Termination
from pokemon_agent.schemas.memory import ActMemory, TaskMemory
from pokemon_agent.world import Facts, FrameObservation, TaskScene


def _task_input() -> TaskInput:
    return TaskInput(
        run_id="r1",
        episode_id="e1",
        goal=Goal(goal_id="g1", goal="到达城镇", success_criteria="换图", max_steps=3),
        task_id="t1",
        total_acts=10,
        knowledge=["episode inherited knowledge"],
    )


def _act() -> ActMemory:
    return ActMemory(
        before=ActMemory.Observation(facts={"overlay": "none"}, step=10, scene=""),
        action="up",
        after=ActMemory.Observation(facts={"overlay": "none"}, step=11, scene=""),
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


def _background_memory() -> TaskMemory:
    return TaskMemory(
        run_id="r1",
        episode_id="older-episode",
        task_goal_id="older-goal",
        task_id="older-task",
        goal="先前任务",
        termination="goal_done",
        steps_used=1,
        total_acts=1,
        summary="先前任务摘要",
        quality_score=0.8,
        quality_rationale="清楚",
        facts=[],
        pointers=[],
        index={"headline": "先前任务", "keys": [], "evidence": []},
        reason="",
        summary_source="llm",
    )


def _save_act(fake: Any, act: ActMemory) -> None:
    fake.memory.memorize(
        FromHarnessToMemoryToolMemorizeReq(
            records=[FromHarnessToMemoryToolMemorizeRecord(kind="act", payload=act.model_dump())]
        )
    )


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
        self.requests: list[FromHarnessToBrainToolSummarizeTaskReq] = []

    def summarize_task(self, req: FromHarnessToBrainToolSummarizeTaskReq) -> Any:
        self.requests.append(req)
        return self.delegate.summarize_task(req)


def _context_update(
    state: TaskState, act: ActMemory, background: list[Any], *, step: int
) -> dict[str, Any]:
    task_ctx = state.task_ctx.model_copy(
        update={
            "observation": FrameObservation(
                facts=Facts(overlay="none"), step=11, scene=TaskScene.WALK
            ),
            "working_set": [act],
            "knowledge": ["task retrieved knowledge"],
            "knowledge_loaded": True,
            "background": background,
            "background_loaded": True,
        }
    )
    return {"step": step, "task_ctx": task_ctx}


def _error_graph(
    act: ActMemory, background: list, failure: BudgetExhausted, *, judge: bool
) -> CompiledStateGraph:
    graph = StateGraph(TaskState, context_schema=TaskRuntime)

    def prepare(state: TaskState) -> dict[str, Any]:
        return _context_update(state, act, background, step=1 if judge else 0)

    def fail(_state: TaskState) -> dict[str, Any]:
        raise failure

    graph.add_node("prepare", prepare)
    if judge:
        graph.add_node("judge", review_and_judge)
        graph.add_edge("prepare", "judge")
        graph.add_node("fail", fail)
        graph.add_edge("judge", "fail")
    else:
        graph.add_node("fail", fail)
        graph.add_edge("prepare", "fail")
    graph.set_entry_point("prepare")
    graph.add_edge("fail", END)
    return graph.compile()


def test_task_error_summary_reuses_last_judge_knowledge_and_background(
    tmp_path: Path,
) -> None:
    fake = build_fake(tmp_path)
    act = _act()
    _save_act(fake, act)
    background = [memory_node(_background_memory())]
    judger = _RecordingJudger()
    summarizer = _RecordingSummarizer(fake.run_rt.episode.task.task_summarizer)
    fake.run_rt.episode.task.judger = judger
    fake.run_rt.episode.task.task_summarizer = summarizer
    failure = BudgetExhausted("task.plan_task", reason="budget_exhausted")

    output = run_task(
        fake.run_rt.episode.task,
        _error_graph(act, background, failure, judge=True),
        task_input=_task_input(),
    )

    assert output.termination is Termination.ERROR
    assert output.acts == [act]
    assert output.memory is not None
    assert len(judger.requests) == len(summarizer.requests) == 1
    assert summarizer.requests[0].knowledge == judger.requests[0].knowledge
    assert summarizer.requests[0].task_background == judger.requests[0].task_background
    assert summarizer.requests[0].knowledge == (
        "task retrieved knowledge\n\nepisode inherited knowledge"
    )
    assert summarizer.requests[0].task_background == background


def test_task_error_summary_without_a_judge_uses_captured_context_without_crashing(
    tmp_path: Path,
) -> None:
    fake = build_fake(tmp_path)
    act = _act()
    _save_act(fake, act)
    background = [memory_node(_background_memory())]
    summarizer = _RecordingSummarizer(fake.run_rt.episode.task.task_summarizer)
    fake.run_rt.episode.task.task_summarizer = summarizer
    failure = BudgetExhausted("task.perceive", reason="before_judge")

    output = run_task(
        fake.run_rt.episode.task,
        _error_graph(act, background, failure, judge=False),
        task_input=_task_input(),
    )

    assert output.termination is Termination.ERROR
    assert output.acts == [act]
    assert output.memory is not None
    assert len(summarizer.requests) == 1
    assert summarizer.requests[0].knowledge == (
        "task retrieved knowledge\n\nepisode inherited knowledge"
    )
    assert summarizer.requests[0].task_background == background
