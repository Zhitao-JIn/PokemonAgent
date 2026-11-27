"""同一父级下此前 task 的折叠行在键与脚本决策、判定里使用同一视图。"""

import pytest
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY
from _harness_fixtures.memory import memory_note
from _harness_fixtures.prompt_text import index_text

from pokemon_agent.brain import Goal
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceReq,
    FromHarnessToBrainToolJudgeReq,
)
from pokemon_agent.schemas.memory import TaskMemory
from pokemon_agent.world import ActionEntry, ActionSpace, FrameObservation, TaskScene
from tests._doubles.prompt_examples import decision_example as _decide_action
from tests._doubles.prompt_examples.judge_layout_examples import judge_params_for

decide_prompt = _decide_action.build_prompt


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
        index={"headline": "", "keys": [], "evidence": []},
        task_goal_id="",
        reason="",
        summary_source="llm",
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
        task_background=[memory_note(memory) for memory in index],
        budget_context=[],
    )


@pytest.mark.parametrize("script", [False, True])
def test_task_index_is_rendered_by_index_line_in_both_prompts(script: bool) -> None:
    memory = _memory()
    node = memory_note(memory)
    choose = _choose(script, [memory])
    judge = FromHarnessToBrainToolJudgeReq(
        layer="task", goal=choose.goals[0], task_background=[node], ram=None
    )

    decision, verdict = decide_prompt(choose), render_verdict(judge)

    assert index_text(node) in decision and index_text(node) in verdict
    assert "不能证明当前状态或目标已完成" in decision
    assert "背景，不是本 task 完成的证据" in verdict
    empty = decide_prompt(_choose(script, []))
    assert "\n## 背景索引\n" not in empty
    empty_judge = render_verdict(
        FromHarnessToBrainToolJudgeReq(layer="task", goal=choose.goals[0], ram=None)
    )
    assert "## 本局内此前的 task（同一父级下此前的单元" not in empty_judge
    assert "（没有检索到相关知识）" not in empty_judge
    assert "\n## 检索知识\n" not in empty_judge


@pytest.mark.parametrize("script", [False, True])
def test_decide_prompt_no_longer_has_the_cross_episode_section(script: bool) -> None:
    req = _choose(script, [])

    prompt = decide_prompt(req)

    assert "跨局摘要记忆" not in prompt
    assert "episode_memories" not in type(req).model_fields


def render_verdict(req: FromHarnessToBrainToolJudgeReq) -> str:
    """Render the current judgement contract from a harness envelope.

    信封还没有 `layer`（CP3 才接线），这里按 task 层补上再渲染。
    """
    return (
        PromptGateway(DEFAULT_PROMPT_REGISTRY)
        .render("judge_success", judge_params_for("task", req))
        .text
    )
