"""同目标 task 索引在键与脚本决策、判定里使用同一行视图。"""

from functools import partial

import pytest
from _harness_fixtures.app_config import ACTION_LIMITS
from _harness_fixtures.prompt_text import index_text

from pokemon_agent.brain import Goal
from pokemon_agent.prompt import JudgeParams, PromptGateway
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceReq,
    FromHarnessToBrainToolJudgeReq,
)
from pokemon_agent.schemas.memory import TaskMemory
from pokemon_agent.world import ActionEntry, ActionSpace, FrameObservation, TaskScene
from prompt import decision_example as _decide_action

decide_prompt = partial(_decide_action.build_prompt, max_segments=ACTION_LIMITS.max_segments)


def _memory() -> TaskMemory:
    return TaskMemory(
        run_id="r1",
        episode_id="e1",
        task_id="prior",
        goal="去门口",
        termination="goal_done",
        steps_used=3,
        total_acts=0,
        summary="走到门口。然后转身。",
        quality_score=0.5,
        quality_rationale="q",
        facts=[],
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
    )


def _choose(script: bool, index: list[TaskMemory]) -> FromHarnessToBrainToolChooseOnceReq:
    space = ActionSpace(
        names=[] if script else ["up"],
        entries=[ActionEntry(kind="script", name="advance_dialog")] if script else [],
    )
    return FromHarnessToBrainToolChooseOnceReq(
        goals=[Goal(goal="去门口", success_criteria="c")],
        obs=FrameObservation(facts={"overlay": "none"}, step=0, scene=TaskScene.WALK),
        space=space,
        memories=[],
        task_background=index,
    )


@pytest.mark.parametrize("script", [False, True])
def test_task_index_is_rendered_by_index_line_in_both_prompts(script: bool) -> None:
    memory = _memory()
    choose = _choose(script, [memory])
    judge = FromHarnessToBrainToolJudgeReq(goal=choose.goals[0], task_background=[memory])

    decision, verdict = decide_prompt(choose), render_verdict(judge)

    assert index_text(memory) in decision and index_text(memory) in verdict
    assert "不能证明当前状态或目标已完成" in decision
    assert "背景，不是本 task 完成的证据" in verdict
    empty = decide_prompt(_choose(script, []))
    assert "\n## 背景索引\n" not in empty
    empty_judge = render_verdict(FromHarnessToBrainToolJudgeReq(goal=choose.goals[0]))
    assert "## 本局内此前同目标的 task（背景，不是本 task 完成的证据）" not in empty_judge
    assert "（没有检索到相关知识）" not in empty_judge
    assert "\n## 检索知识\n" not in empty_judge


@pytest.mark.parametrize("script", [False, True])
def test_decide_prompt_no_longer_has_the_cross_episode_section(script: bool) -> None:
    req = _choose(script, [])

    prompt = decide_prompt(req)

    assert "跨局摘要记忆" not in prompt
    assert "episode_memories" not in type(req).model_fields


def render_verdict(req: FromHarnessToBrainToolJudgeReq) -> str:
    """Render the current judgement contract from a harness envelope."""
    return (
        PromptGateway(None)
        .render("judge_success", JudgeParams.model_validate(req.model_dump(mode="json")))
        .text
    )
