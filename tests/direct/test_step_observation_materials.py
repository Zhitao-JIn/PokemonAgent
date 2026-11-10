"""逐键观察经真实门面转成提示词素材，统一用于选择、判定、校验和摘要。"""

import json

from _harness_fixtures.app_config import DEFAULT_APP_CONFIG
from _harness_fixtures.brain import _Brain

from pokemon_agent.brain import Goal
from pokemon_agent.direct.brain_tool import (
    Judger,
    TaskSummarizer,
    Verifier,
    decide_prompt_params,
)
from pokemon_agent.direct.call_policy import CallPolicy
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceReq,
    FromHarnessToBrainToolJudgeReq,
    FromHarnessToBrainToolSummarizeTaskReq,
    FromHarnessToBrainToolVerifyReq,
)
from pokemon_agent.schemas.memory import ActMemory
from pokemon_agent.world import ActionSpace, FrameObservation, TaskScene


def memory() -> ActMemory:
    place = {"map_id": 1, "x": 2, "y": 3}
    ram = {"in_battle": False, "money": 100, "bag": [], "party": []}
    before = {"step": 0, "place": place, "scene": "walk", "facts": {"overlay": "none"}, "ram": ram}
    observations = [
        {
            "step": 1,
            "place": place,
            "facing": "north",
            "scene": "walk",
            "overlay": "none",
            "dialog_text": "ALPHA",
            "ram": ram,
        },
        {
            "step": 2,
            "place": place,
            "facing": "north",
            "scene": "walk",
            "overlay": "none",
            "dialog_text": "BETA",
            "ram": ram,
        },
        {
            "step": 3,
            "place": place,
            "facing": "north",
            "scene": "walk",
            "overlay": "none",
            "dialog_text": "ALPHA",
            "ram": ram,
        },
    ]
    return ActMemory.model_validate(
        {
            "before": before,
            "after": before,
            "step": 0,
            "episode_id": "ep",
            "task_id": "t",
            "task_goal_id": "tg",
            "run_id": "r",
            "action": "script:advance_dialog()",
            "observations": observations,
            "before_frame": None,
            "after_frame": None,
            "outcome": {
                "content": [
                    {
                        "type": "text",
                        "text": '{"visible_exits":[{"map_id":40,"warp":0}]}',
                    }
                ],
                "structuredContent": {"visible_exits": [{"map_id": 40, "warp": 0}]},
            },
        }
    )


def test_chooser_receives_structured_outcome_and_all_changes_in_prompt() -> None:
    entry = memory()
    obs = FrameObservation(step=1, scene=TaskScene.WALK, facts={"overlay": "none"})
    request = FromHarnessToBrainToolChooseOnceReq(
        goals=[Goal(goal="g", success_criteria="c")],
        obs=obs,
        space=ActionSpace(names=["a"]),
        memories=[entry],
        last_outcome=entry.outcome,
        budget_context=[],
    )

    params = decide_prompt_params(request)
    text = PromptGateway(None).render("decide_action", params).text

    assert [change.text for change in params.memories[0].changes] == ["ALPHA", "BETA", "ALPHA"]
    assert params.last_changes == params.memories[0].changes
    assert params.last_outcome is not None
    assert params.last_outcome.content[0]["text"].find('"visible_exits"') >= 0
    assert "observations" not in params.memories[0].model_dump()
    assert '"visible_exits"' in text and '"warp":0' in text
    assert text.count('"visible_exits"') == 1
    assert "观察变化" in text and "BETA" in text
    assert text.count("ALPHA") >= 2


def test_judge_verify_and_task_summary_receive_the_same_evidence() -> None:
    entry = memory()
    brain = _Brain(lambda _: False, lambda _: False, lambda _: False, 1)
    policy = CallPolicy(retry=DEFAULT_APP_CONFIG.retry, request_timeout_s=30, image_cap=4)
    gateway = PromptGateway(None)
    judge = Judger(brain, policy=policy, prompt_gateway=gateway)
    verify = Verifier(brain, policy=policy, prompt_gateway=gateway)
    summary = TaskSummarizer(brain, policy=policy, prompt_gateway=gateway)

    judged = judge.judge(
        FromHarnessToBrainToolJudgeReq(
            layer="task", goal=Goal(goal="g", success_criteria="c"), act_memories=[entry]
        )
    )
    verified = verify.verify(FromHarnessToBrainToolVerifyReq(goal="g", entries=[entry]))
    summarized = summary.summarize_task(
        FromHarnessToBrainToolSummarizeTaskReq(
            entries=[entry],
            verdicts=[],
            task_goal_id="e",
            task_id="t",
            episode_id="ep",
            run_id="r",
            goal="g",
            success_criteria="c",
            knowledge="",
            task_background=[],
            termination="goal_done",
            steps_used=1,
            max_steps=3,
        )
    )

    for result in (judged, verified, summarized):
        prompt = result.calls[0].payload["prompt"]
        assert "ALPHA" in prompt and "BETA" in prompt and "visible_exits" in prompt
    assert summarized.memory.task_goal_id == "e"


def test_navigation_outcome_drops_per_key_observations_from_memory_material() -> None:
    """导航脚本遇非行走画面即停，逐键观察不补充 before/after，历史里不再渲染。"""
    entry = memory().model_copy(update={"action": "script:walk_to(x=13, y=5)"})
    payload = {
        "ok": False,
        "code": "exit_required",
        "data": {
            "ok": False,
            "code": "exit_required",
            "target_cell": "D",
            "steps_used": 0,
            "reason": "目标是门；按 visible_exits 的 to_map_name 选出口，再调用 exit_map",
            "observations": [{"step": 1, "place": {"map_id": 0, "x": 11, "y": 1}}],
        },
        "error": None,
    }
    entry = entry.model_copy(
        update={
            "outcome": ActMemory.CallToolResult(
                content=[{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]
            )
        }
    )
    obs = FrameObservation(step=1, scene=TaskScene.WALK, facts={"overlay": "none"})
    request = FromHarnessToBrainToolChooseOnceReq(
        goals=[Goal(goal="g", success_criteria="c")],
        obs=obs,
        space=ActionSpace(names=["a"]),
        memories=[entry],
        last_outcome=entry.outcome,
        budget_context=[],
    )

    text = PromptGateway(None).render("decide_action", decide_prompt_params(request)).text

    assert "exit_required" in text and "to_map_name" in text
    assert '"observations"' not in text


def test_long_script_observations_are_not_truncated_in_memory_material() -> None:
    entry = memory()
    template = entry.observations[0].model_dump(mode="json")
    observations = [
        ActMemory.Observation.StepObs.model_validate(
            {**template, "step": step, "dialog_text": f"LINE {step:03d}"}
        )
        for step in range(1, 201)
    ]
    entry = entry.model_copy(update={"observations": observations})
    obs = FrameObservation(step=1, scene=TaskScene.WALK, facts={"overlay": "none"})
    request = FromHarnessToBrainToolChooseOnceReq(
        goals=[Goal(goal="g", success_criteria="c")],
        obs=obs,
        space=ActionSpace(names=["a"]),
        memories=[entry],
        last_outcome=entry.outcome,
        budget_context=[],
    )

    params = decide_prompt_params(request)
    text = PromptGateway(None).render("decide_action", params).text

    assert len(params.memories[0].changes) == 200
    assert len(params.last_changes) == 200
    assert "LINE 001" in text and "LINE 200" in text
