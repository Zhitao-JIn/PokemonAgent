"""T-KNOW：task 自己按"task goal + 当前帧"检索一次知识，并让它排在 episode 知识之前。

**为什么用合成记录**：知识库现状（spec 第六节）里没有任何一条写明"常青市宝可梦中心
在哪"——补那条数据是人维护知识的事，不在本任务范围内。本用例验的是**机制**：
task 的目标进 query、命中的记录进 `task_ctx.knowledge`、进 choose prompt 时排在
episode 交下来的知识之前且不重复。
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY
from _harness_fixtures.harness import build_fake
from _harness_fixtures.memlab import FakeMemlabMcpTool, knowledge_chunk

from pokemon_agent.brain import Action, Goal
from pokemon_agent.harness.task.perceive.retrieve_task_knowledge import retrieve_task_knowledge
from pokemon_agent.harness.task.plan_task import plan_task
from pokemon_agent.harness.task.task_state import TaskContext, TaskState, task_prompt_knowledge
from pokemon_agent.mcpclient import MemlabTool
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceResp,
    ModelCall,
)
from pokemon_agent.schemas.harness.domain import TraceKind
from pokemon_agent.world import ActionSpace, Facts, FrameObservation, TaskScene

TASK_GOAL = "去常青市的宝可梦中心恢复体力"
KNOWLEDGE_BODY = (
    "从 1 号道路（地图 12）的南出口向北走，可以到常青市；常青市宝可梦中心在市中心北侧。"
)
EPISODE_KNOWLEDGE = "常青市有商店和宝可梦中心，柜台对话可以恢复体力。"
KNOWLEDGE_UUID = "a" * 32
KNOWLEDGE_TITLE = "常青市"
KNOWLEDGE = f"## {KNOWLEDGE_TITLE}\n{KNOWLEDGE_BODY}"


def _observation() -> FrameObservation:
    return FrameObservation(
        step=0,
        scene=TaskScene.WALK,
        place={"map_id": 12, "x": 13, "y": 8},
        facts=Facts(overlay="none", facing="south"),
    )


def _knowledge_remote() -> FakeMemlabMcpTool:
    return FakeMemlabMcpTool(
        knowledge_hits=[knowledge_chunk(KNOWLEDGE_UUID, KNOWLEDGE_TITLE, KNOWLEDGE_BODY)]
    )


class _Trace:
    def __init__(self) -> None:
        self.appended: list = []

    def append(self, req) -> None:
        self.appended.append(req)


class _RecordingChooser:
    def __init__(self) -> None:
        self.requests: list = []

    def choose(self, req) -> FromHarnessToBrainToolChooseOnceResp:
        self.requests.append(req)
        return FromHarnessToBrainToolChooseOnceResp(
            action=Action(key="up"),
            calls=[ModelCall(payload={"started_at": 0.0, "ended_at": 0.0})],
        )


def _state(*, knowledge: list[str] | None = None) -> TaskState:
    return TaskState(
        run_id="r1",
        episode_id="e1",
        task_id="t1",
        total_acts=0,
        goal=Goal(goal_id="t1", goal=TASK_GOAL, success_criteria="在中心里", max_steps=5),
        knowledge=knowledge if knowledge is not None else [EPISODE_KNOWLEDGE],
        task_ctx=TaskContext(observation=_observation()),
    )


def _runtime(remote: FakeMemlabMcpTool, trace: _Trace) -> SimpleNamespace:
    """`Runtime` 的最小替身：单元只读 `runtime.context.{memlab,trace,config}`。"""
    config = SimpleNamespace(
        prompt_renderer=PromptGateway(DEFAULT_PROMPT_REGISTRY),
        memory=SimpleNamespace(recall_limit=5),
    )
    return SimpleNamespace(
        context=SimpleNamespace(
            prompt_renderer=PromptGateway(DEFAULT_PROMPT_REGISTRY),
            memlab=MemlabTool(remote),
            trace=trace,
            config=config,
        )
    )


def test_task_knowledge_query_carries_the_task_goal_and_the_frame() -> None:
    remote, trace = _knowledge_remote(), _Trace()

    update = retrieve_task_knowledge(_state(), _runtime(remote, trace))

    query, _ = remote.knowledge_queries[0]
    assert TASK_GOAL in query, "task 目标必须进 query——否则检索的还是局级口径"
    assert "map:12" in query and "scene:walk" in query, "当前帧的特征也要在 query 里"
    ctx = update["task_ctx"]
    assert ctx.knowledge == [KNOWLEDGE]
    assert ctx.knowledge_loaded
    (event,) = trace.appended
    assert event.kind is TraceKind.READ_KNOWLEDGE
    assert event.meta["source"] == "retrieve_task_knowledge"
    assert event.refs == [KNOWLEDGE_UUID], "refs 记命中的原子 UUID"


def test_task_knowledge_is_searched_only_once_per_task() -> None:
    remote, trace = _knowledge_remote(), _Trace()
    runtime = _runtime(remote, trace)

    first = retrieve_task_knowledge(_state(), runtime)
    state = _state().model_copy(update=first)

    assert retrieve_task_knowledge(state, runtime) == {}
    assert len(remote.knowledge_queries) == 1
    assert len(trace.appended) == 1


def test_task_prompt_knowledge_puts_task_knowledge_first_and_dedupes() -> None:
    state = _state(knowledge=[EPISODE_KNOWLEDGE, KNOWLEDGE]).model_copy(
        update={"task_ctx": TaskContext(observation=_observation(), knowledge=[KNOWLEDGE])}
    )

    merged = task_prompt_knowledge(state)

    assert merged == [KNOWLEDGE, EPISODE_KNOWLEDGE]
    assert merged.count(KNOWLEDGE) == 1


def test_plan_task_sends_task_knowledge_before_episode_knowledge(tmp_path: Path) -> None:
    fake = build_fake(tmp_path)
    runtime = fake.run_rt.episode.task
    chooser = _RecordingChooser()
    runtime.chooser = chooser
    runtime.trace = _Trace()

    state = _state().model_copy(
        update={
            "task_ctx": TaskContext(
                observation=_observation(),
                action_space=ActionSpace(names=["up"]),
                knowledge=[KNOWLEDGE],
                knowledge_loaded=True,
            )
        }
    )

    plan_task(state, SimpleNamespace(context=runtime))

    knowledge = chooser.requests[0].knowledge
    assert knowledge.startswith(KNOWLEDGE)
    assert knowledge.index(KNOWLEDGE) < knowledge.index(EPISODE_KNOWLEDGE)
    assert knowledge.count(KNOWLEDGE) == 1, "同一段全文不许在 prompt 里出现两次"
