"""Tool 层图片裁剪与调用过程 warning 的外部行为。"""

from _doubles.llm import ScriptedJudge, ScriptedLLM, text_reply, vision_reply
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY, call_policy

from pokemon_agent.brain import Action, Brain, Goal
from pokemon_agent.brain.errors import EmptyCompletion
from pokemon_agent.brain.interface import ChooseResult
from pokemon_agent.brain.interface import ModelCall as BrainModelCall
from pokemon_agent.direct.brain_tool import Chooser, Decomposer, Judger, Planner, RunSummarizer
from pokemon_agent.direct.call_policy import CallPolicy
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import (
    FromHarnessToBrainToolChooseOnceReq,
    FromHarnessToBrainToolDecomposeReq,
    FromHarnessToBrainToolJudgeReq,
    FromHarnessToBrainToolPlanOnceReq,
    FromHarnessToBrainToolSummarizeRunReq,
)
from pokemon_agent.schemas.harness.domain import Termination
from pokemon_agent.schemas.memory import EpisodeMemory, TaskMemory
from pokemon_agent.world import ActionSpace, FrameObservation, TaskScene


def _episode_memory() -> EpisodeMemory:
    return EpisodeMemory(
        run_id="run",
        run_goal="goal",
        episode_id="episode",
        goal="episode goal",
        steps=2,
        summary="summary",
        quality_score=0.5,
        quality_rationale="quality",
        first_frame="frame-old",
        last_frame="frame-new",
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        episode_goal_id="",
        acts_used=0,
        termination="",
        reason="",
        summary_source="llm",
    )


def _task_memory() -> TaskMemory:
    return TaskMemory(
        run_id="run",
        episode_id="episode",
        task_id="task",
        goal="task goal",
        steps_used=2,
        total_acts=2,
        summary="summary",
        quality_score=0.5,
        quality_rationale="quality",
        first_frame="frame-old",
        last_frame="frame-new",
        facts=[],
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        task_goal_id="",
        termination="",
        reason="",
        summary_source="llm",
    )


def _capped_policy(*, max_attempts: int = 1) -> CallPolicy:
    return CallPolicy(
        retry=call_policy(max_attempts=max_attempts).retry,
        request_timeout_s=60,
        image_cap=1,
    )


def test_image_cap_and_timeout_clamp_are_added_to_supported_call_ledgers() -> None:
    plan_json = '{"new_items": [], "updates": [], "execution_order": null, "why": "ok"}'
    summary_json = (
        '{"summary": "s", "reason": "r", "reusable_patterns": [], '
        '"critical_decisions": [], "failure_points": [], "quality_score": 0.5, '
        '"quality_rationale": "q", "applicable_scenes": [], "tags": [], '
        '"markdown": "s", "index": {"headline": "", "keys": [], "evidence": []}}'
    )
    plan_memory = _episode_memory()
    task_memory = _task_memory()
    prompt_gateway = PromptGateway(DEFAULT_PROMPT_REGISTRY)

    plan_response = Planner(
        Brain(plan_llm=ScriptedLLM(text_reply(plan_json, timeout_s=12))),
        policy=_capped_policy(),
        prompt_gateway=prompt_gateway,
    ).plan(
        FromHarnessToBrainToolPlanOnceReq(
            run_goal=Goal(goal="run goal", success_criteria="done"),
            run_id="run",
            plan=[],
            episode_memories=[plan_memory],
            max_push=1,
        )
    )
    decompose_response = Decomposer(
        Brain(plan_llm=ScriptedLLM(text_reply(plan_json, timeout_s=12))),
        policy=_capped_policy(),
        prompt_gateway=prompt_gateway,
    ).decompose(
        FromHarnessToBrainToolDecomposeReq(
            goal=Goal(goal="episode goal", success_criteria="done"),
            observation=FrameObservation(facts={"overlay": "none"}, step=0, scene=TaskScene.WALK),
            task_memories=[task_memory],
            max_tasks=1,
            budget_context=[],
        )
    )
    judge_response = Judger(
        Brain(
            judge_llm=ScriptedJudge(
                vision_reply('{"decision": "continue", "why": "more"}', timeout_s=12)
            )
        ),
        policy=_capped_policy(),
        prompt_gateway=prompt_gateway,
    ).judge(
        FromHarnessToBrainToolJudgeReq(
            layer="task",
            ram=None,
            goal=Goal(goal="task goal", success_criteria="done"),
            task_memories=[task_memory],
        )
    )
    run_summary_response = RunSummarizer(
        Brain(summary_llm=ScriptedJudge(vision_reply(summary_json, timeout_s=12))),
        policy=_capped_policy(),
        prompt_gateway=prompt_gateway,
    ).summarize_run(
        FromHarnessToBrainToolSummarizeRunReq(
            run_id="run",
            run_goal="run goal",
            success_criteria="done",
            knowledge="",
            run_background=[],
            goals=[],
            episode_memories=[_episode_memory()],
            termination=Termination.GOAL_DONE,
            judge_reason="done",
            episodes=1,
            succeeded=1,
            acts_used=2,
            max_episodes=2,
        )
    )

    for calls in (
        plan_response.calls,
        decompose_response.calls,
        judge_response.calls,
        run_summary_response.calls,
    ):
        assert calls[-1].payload["warn_images_capped"] == "1"
        assert calls[-1].payload["warn_request_timeout_clamped"] == "12.0"


def test_retry_after_empty_completion_marks_thinking_forced_off() -> None:
    valid_plan = '{"new_items": [], "updates": [], "execution_order": null, "why": "ok"}'
    provider = ScriptedLLM(
        EmptyCompletion(10, 8, "stop"),
        text_reply(valid_plan, timeout_s=12),
    )

    response = Planner(
        Brain(plan_llm=provider),
        policy=_capped_policy(max_attempts=2),
        prompt_gateway=PromptGateway(DEFAULT_PROMPT_REGISTRY),
    ).plan(
        FromHarnessToBrainToolPlanOnceReq(
            run_goal=Goal(goal="run goal", success_criteria="done"),
            run_id="run",
            plan=[],
            episode_memories=[],
            max_push=1,
        )
    )

    assert "warn_thinking_forced_off" not in response.calls[0].payload
    assert response.calls[1].payload["warn_thinking_forced_off"] == "true"
    assert response.calls[1].payload["warn_request_timeout_clamped"] == "12.0"


class _SingleKeyBrain:
    def __init__(self, action: Action) -> None:
        self.action = action

    def choose(self, **_kwargs: object) -> ChooseResult:
        return ChooseResult(
            action=self.action,
            calls=[
                BrainModelCall(
                    payload={
                        "ok": "true",
                        "prompt": "choose",
                        "timeout_s": "60",
                        "started_at": 0.0,
                        "ended_at": 0.0,
                    }
                )
            ],
        )


def test_chooser_returns_the_brain_key_without_normalization_warning() -> None:
    action = Action(key="a")
    brain = _SingleKeyBrain(action)

    response = Chooser(
        brain,
        policy=_capped_policy(),
        prompt_gateway=PromptGateway(DEFAULT_PROMPT_REGISTRY),
    ).choose(
        FromHarnessToBrainToolChooseOnceReq(
            goals=[Goal(goal="task goal", success_criteria="done")],
            obs=FrameObservation(facts={"overlay": "none"}, step=0, scene=TaskScene.WALK),
            space=ActionSpace(names=["a"]),
            memories=[],
            budget_context=[],
        )
    )

    assert response.action == action
    assert all(
        not any(name.startswith("warn_") for name in call.payload) for call in response.calls
    )
