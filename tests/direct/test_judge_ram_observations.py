"""Current run RAM is rendered as one typed reading without trace metadata."""

import json
from collections.abc import Sequence

import pytest
from _harness_fixtures.app_config import DEFAULT_PROMPT_REGISTRY, call_policy
from _harness_fixtures.brain import _Brain
from pydantic import ValidationError

from evals.agent_goal_run.scorer.result_grade import final_evidence
from evals.agent_goal_run.solver.record import RunAttemptResult
from pokemon_agent.brain import Goal
from pokemon_agent.brain.interface import JudgeResult, ModelCall
from pokemon_agent.direct.brain_tool import Judger
from pokemon_agent.prompt import PromptGateway
from pokemon_agent.schemas.harness import FromHarnessToBrainToolJudgeReq, TraceEvent
from pokemon_agent.world import RamReadout


class _RecordingBrain(_Brain):
    """实现同一 Brain 契约，记录最终模型输入而不调用 API。"""

    def __init__(self) -> None:
        super().__init__(
            task=lambda _: False, episode=lambda _: False, run=lambda _: False, tasks_per_plan=1
        )
        self.prompt = ""
        self.calls = 0

    def judge(self, *, prompt: str, images: Sequence[str] = ()) -> JudgeResult:
        """记录素材，返回可解析结论。"""
        self.prompt = prompt
        self.calls += 1
        return JudgeResult(
            decision="continue",
            why="证据已收到",
            calls=[ModelCall(payload={"started_at": 0.0, "ended_at": 0.0})],
        )


def _reading() -> RamReadout:
    """一帧的结构化 RAM 读数。"""
    return RamReadout(
        in_battle=False,
        evaluation={
            "party": [],
            "box_number": 3,
            "box": [],
            "pc_items": {},
            "active_index": 0,
            "enemy_signature": "",
            "battle_kind": 0,
            "pending_move": 0,
            "learning_index": 0,
        },
        covered=True,
        text_source="decode",
        menu={"current_item": 0, "max_item": 0, "top_x": 0},
        money=100,
        bag=[],
        party=[{"species": 1, "level": 7, "hp": 25, "max_hp": 25, "status": "ok"}],
        decoded={"dialog_text": "", "options": [], "cursor": ""},
    )


def test_run_judge_renders_current_ram_without_trace_metadata() -> None:
    ram = _reading()
    request = FromHarnessToBrainToolJudgeReq(
        layer="run",
        goal=Goal(goal="核对状态", success_criteria="字段符合目标值"),
        ram=ram,
    )
    brain = _RecordingBrain()

    Judger(
        brain, policy=call_policy(), prompt_gateway=PromptGateway(DEFAULT_PROMPT_REGISTRY)
    ).judge(request)

    assert brain.calls == 1
    assert "### 当前 RAM 读数\n\n" + ram.model_dump_json() in brain.prompt
    ram_block = brain.prompt.split("### 当前 RAM 读数\n\n", 1)[1].split("\n## ", 1)[0]
    assert ram_block.strip() == ram.model_dump_json()
    assert not any(
        label in ram_block
        for label in ('"uuid"', '"time"', '"seq"', '"source"', '"step"', '"trace"')
    )
    event = TraceEvent(
        uuid="judge-call",
        seq=5,
        kind="judge_call",
        type="model_call",
        started_at=101,
        ended_at=102,
        meta=json.dumps(
            {
                "run_id": "r",
                "branch": "main",
                "source": "run.review_and_judge",
                "episode_id": "r",
                "task_id": "r",
                "step": 1,
            }
        ),
        content=json.dumps(
            {
                "prompt_task": "judge_success",
                "prompt": brain.prompt,
                "raw": "continue",
                "images": [],
            }
        ),
    )
    attempt = RunAttemptResult(time_index=1, run_id="r", trace_events=[event])

    assert final_evidence(attempt) == brain.prompt


def test_none_ram_produces_no_current_ram_subblock() -> None:
    request = FromHarnessToBrainToolJudgeReq(
        layer="episode",
        goal=Goal(goal="目标", success_criteria="条件"),
        ram=None,
    )
    brain = _RecordingBrain()

    Judger(
        brain, policy=call_policy(), prompt_gateway=PromptGateway(DEFAULT_PROMPT_REGISTRY)
    ).judge(request)

    assert "### 当前 RAM 读数" not in brain.prompt
    assert request.model_dump(mode="json")["ram"] is None


def test_judge_request_requires_ram_field() -> None:
    with pytest.raises(ValidationError):
        FromHarnessToBrainToolJudgeReq(
            layer="run",
            goal=Goal(goal="目标", success_criteria="条件"),
        )
