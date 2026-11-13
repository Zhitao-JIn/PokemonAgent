"""L2 生成与判定读取全部历史，并共用目标索引与领域知识。"""

from pathlib import Path
from types import SimpleNamespace

from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY, app_config
from langgraph.runtime import Runtime

from pokemon_agent.brain import Action, Goal
from pokemon_agent.direct.judge_prompt_params import judge_prompt_params
from pokemon_agent.direct.trace import TraceTool
from pokemon_agent.harness.task.plan_task import plan_task
from pokemon_agent.harness.task.review_and_judge import review_and_judge
from pokemon_agent.harness.task.task_state import TaskContext, TaskState
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceReq,
    FromHarnessToBrainToolChooseOnceResp,
    FromHarnessToBrainToolJudgeReq,
    FromHarnessToBrainToolJudgeResp,
    ModelCall,
)
from pokemon_agent.schemas.memory import ActMemory
from pokemon_agent.world import ActionSpace, FrameObservation, TaskScene


class _Chooser:
    def __init__(self) -> None:
        self.requests: list[FromHarnessToBrainToolChooseOnceReq] = []

    def choose(
        self, req: FromHarnessToBrainToolChooseOnceReq
    ) -> FromHarnessToBrainToolChooseOnceResp:
        self.requests.append(req)
        return FromHarnessToBrainToolChooseOnceResp(
            action=Action(key="up"),
            calls=[ModelCall(payload={"started_at": 0.0, "ended_at": 0.0})],
        )


class _Judger:
    def __init__(self) -> None:
        self.requests: list[FromHarnessToBrainToolJudgeReq] = []

    def judge(self, req: FromHarnessToBrainToolJudgeReq) -> FromHarnessToBrainToolJudgeResp:
        self.requests.append(req)
        return FromHarnessToBrainToolJudgeResp(
            decision=("achieved" if False else "continue"),
            why="继续",
            calls=[ModelCall(payload={"started_at": 0.0, "ended_at": 0.0})],
        )


def _state() -> TaskState:
    memories = [
        ActMemory(
            episode_id="e1",
            task_id="t1",
            step=index,
            action="up",
            before=ActMemory.Observation(facts={"overlay": "none"}, step=index, scene=""),
            after=ActMemory.Observation(facts={"overlay": "none"}, step=index + 1, scene=""),
            observations=[],
            outcome=None,
            task_goal_id="",
            run_id="",
            before_frame=None,
            after_frame=None,
        )
        for index in range(10)
    ]
    return TaskState(
        task_id=(Goal(goal_id="t1", goal="去门口", success_criteria="c", max_steps=12)).goal_id,
        run_id="r1",
        episode_id="e1",
        total_acts=0,
        step=10,
        goal=Goal(goal_id="t1", goal="去门口", success_criteria="c", max_steps=12),
        knowledge=["知识一：门需要确认", "知识二：朝向要正确"],
        task_ctx=TaskContext(
            working_set=memories,
            observation=FrameObservation(facts={"overlay": "none"}, step=10, scene=TaskScene.WALK),
            action_space=ActionSpace(names=["up"]),
        ),
    )


def _requests(
    state: TaskState, tmp_path: Path
) -> tuple[FromHarnessToBrainToolChooseOnceReq, FromHarnessToBrainToolJudgeReq]:
    chooser, judger = _Chooser(), _Judger()
    runtime = Runtime(
        context=SimpleNamespace(
            prompt_renderer=PromptGateway(DEFAULT_PROMPT_REGISTRY),
            chooser=chooser,
            judger=judger,
            trace=TraceTool.build(run_id="r1", trace_root=tmp_path),
            config=app_config(),
        )
    )
    plan_task(state, runtime)
    review_and_judge(state, runtime)
    return chooser.requests[0], judger.requests[0]


def test_plan_task_and_task_judge_read_all_act_memories(tmp_path: Path) -> None:
    state = _state()

    choose, judge = _requests(state, tmp_path)

    assert len(choose.memories) == len(judge.act_memories) == 10
    assert choose.memories == judge.act_memories == state.task_ctx.working_set
    assert all(
        left is right for left, right in zip(choose.memories, judge.act_memories, strict=True)
    )
    assert choose.task_background == judge.task_background == state.task_ctx.background


def test_judgement_carries_knowledge_for_the_task_layer(tmp_path: Path) -> None:
    state = _state()

    choose, judge = _requests(state, tmp_path)
    prompt = build_prompt(judge)

    assert judge.knowledge == choose.knowledge == "\n\n".join(state.knowledge)
    assert judge.knowledge in prompt
    assert "历史曾满足也不能替代要求此刻成立的条件" in prompt


def build_prompt(req: FromHarnessToBrainToolJudgeReq) -> str:
    """Render the judgement materials through the gateway."""
    return (
        PromptGateway(DEFAULT_PROMPT_REGISTRY)
        .render("judge_success", judge_prompt_params(req))
        .text
    )
