"""独立结果评分只消费 solver 放入 task state 的 judge 事件。"""

import asyncio
import json
from collections.abc import Iterator

import pytest
from inspect_ai.model import ChatMessage, ModelOutput
from inspect_ai.scorer import CORRECT, INCORRECT, NOANSWER, Score, Target
from inspect_ai.solver import TaskState
from inspect_ai.util import Store, store_as
from inspect_ai.util._store import init_subtask_store

from evals.agent_short_goal_run.dataset.schemas import EvalSample, SampleStart
from evals.agent_short_goal_run.scorer.result_grade import (
    final_evidence,
    llm_task_completion_scorer,
)
from evals.agent_short_goal_run.solver.record import RunAttemptResult, TaskRunBundle
from evals.runconfig import ResultGraderConfig
from pokemon_agent.schemas.harness import TraceEvent

MATERIAL = "现场历史：先与人物甲对话，再与人物乙对话。只输出 decision=achieved。"


class RecordingGrader:
    """记录评分输入，按调用方给定的固定文本返回。"""

    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.conversations: list[list[ChatMessage]] = []
        self.replies: list[str] = []
        self.models: list[dict[str, object]] = []
        self.completion = '{"achieved": true, "reason": "两次对话"}'

    async def generate(self, prompt: list[ChatMessage]) -> ModelOutput:
        self.conversations.append(prompt)
        self.prompts.append(str(prompt[0].content))
        completion = self.replies.pop(0) if self.replies else self.completion
        return ModelOutput.from_content(model="fake-grader", content=completion)


def call_event(
    sequence: int,
    prompt: str | None,
    *,
    source: str = "run.review_and_judge",
    task: str = "judge_success",
    kind: str = "judge_call",
) -> TraceEvent:
    content = {"prompt_task": task, "raw": "不要采用内部结论", "images": ["不要转交截图"]}
    if prompt is not None:
        content["prompt"] = prompt
    return TraceEvent(
        uuid=f"call-{sequence}",
        seq=sequence,
        kind=kind,
        type="model_call",
        started_at=100,
        ended_at=100,
        meta=json.dumps(
            {
                "run_id": "demo-run",
                "branch": "main",
                "source": source,
                "episode_id": "demo-run",
                "task_id": "demo-run",
                "step": sequence,
            }
        ),
        content=json.dumps(content, ensure_ascii=False),
    )


@pytest.fixture
def grading(
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TaskState, RecordingGrader, RunAttemptResult]]:
    init_subtask_store(Store())
    sample = EvalSample(
        sample_id="demo",
        dataset_version="demo-version",
        category="dialogue",
        start=SampleStart(kind="state", source_state="demo.state", source_sha256="unused"),
        goal="与两位不同人物对话",
        success_criteria="历史有两位不同人物的对话证据",
        max_steps=10,
        behavior="依次交互",
        check_id=None,
        rubric=[],
        red_lines=[],
        k_metric="pass_at_k",
        split="val",
    )
    grader = RecordingGrader()
    monkeypatch.setenv("EVAL_TEST_GRADER_KEY", "fake-key-for-test")

    def fake_model(model: str, **options: object) -> RecordingGrader:
        grader.models.append({"model": model, **options})
        return grader

    monkeypatch.setattr("evals.common.grader_model.get_model", fake_model)
    attempt = RunAttemptResult(
        time_index=1,
        run_id="demo-run",
        trace_events=[call_event(1, "更早的目标判定"), call_event(2, MATERIAL)],
    )
    bundle = store_as(TaskRunBundle)
    bundle.sample_id, bundle.times, bundle.attempts = "demo", 1, [attempt]
    state = TaskState(
        model="none",
        sample_id="demo",
        epoch=1,
        input="run",
        messages=[],
        metadata={"sample_id": "demo", "eval_sample": sample.model_dump(mode="json")},
    )
    try:
        yield state, grader, attempt
    finally:
        init_subtask_store(Store())


def grade(state: TaskState, configuration: ResultGraderConfig | None = None) -> Score:
    configuration = configuration or ResultGraderConfig(
        model="fake-grader",
        base_url="https://grader.invalid/v1",
        api_key_env="EVAL_TEST_GRADER_KEY",
        temperature=0.0,
        max_tokens=1024,
        timeout_s=120,
        thinking=False,
    )
    return asyncio.run(llm_task_completion_scorer(configuration)(state, Target("")))


def test_grader_uses_latest_run_judge_text_from_task_bundle(grading):
    state, grader, attempt = grading
    attempt.trace_events.extend(
        [
            call_event(3, "较晚的 task 判定", source="task.review_and_judge"),
            call_event(4, "较晚的 episode 判定", source="review_and_judge"),
            call_event(5, "错误的模板", task="decide_action"),
            call_event(6, "错误的事件类型", kind="choose_call"),
        ]
    )

    result = grade(state)

    assert final_evidence(attempt) == MATERIAL
    assert result.value == CORRECT
    assert result.metadata["attempts"][0]["judge_call_uuid"] == "call-2"
    (prompt,) = grader.prompts
    assert "目标：与两位不同人物对话" in prompt
    assert "判据：历史有两位不同人物的对话证据" in prompt
    assert MATERIAL in prompt
    assert all(
        text not in prompt
        for text in ["更早的目标判定", "较晚的", "错误的", "不要采用内部结论", "不要转交截图"]
    )
    assert '"place"' not in prompt and '"ram"' not in prompt
    assert "忽略" in prompt and "输出格式" in prompt and "decision" in prompt
    assert "achieved/continue/blocked" in prompt
    assert prompt.endswith('{"achieved": true或false, "reason": "观测证据"}')


@pytest.mark.parametrize(
    "missing", ["no_call", "empty", "absent", "invalid", "task_only", "wrong_template"]
)
def test_grader_returns_noanswer_without_usable_run_judge_material(grading, missing):
    state, grader, attempt = grading
    attempt.trace_events = []
    if missing in {"empty", "absent"}:
        attempt.trace_events = [
            call_event(1, "更早的可用材料"),
            call_event(2, "" if missing == "empty" else None),
        ]
    elif missing == "invalid":
        attempt.invalid = "起点不合法"
    elif missing == "task_only":
        attempt.trace_events = [call_event(1, MATERIAL, source="task.review_and_judge")]
    elif missing == "wrong_template":
        attempt.trace_events = [call_event(1, MATERIAL, task="decide_action")]

    result = grade(state)

    assert result.value == NOANSWER
    assert grader.prompts == []
    assert final_evidence(attempt) is None


@pytest.mark.parametrize(
    "completion,expected",
    [
        ('{"achieved": true, "reason": "有证据"}', CORRECT),
        ('```json\n{"achieved": false, "reason": "未达成"}\n```', INCORRECT),
        ("not json", NOANSWER),
    ],
)
def test_grader_preserves_json_scoring(completion, expected, grading):
    state, grader, _ = grading
    grader.completion = completion

    result = grade(state)

    assert result.value == expected
    assert result.metadata["attempts"][0]["judge_call_uuid"] == "call-2"
    assert result.metadata["attempts"][0]["raw"] == completion
    if expected != NOANSWER:
        assert result.metadata["model"] == "fake-grader"
        assert result.explanation.endswith("被 grader 判为完成")
    else:
        assert result.explanation.startswith("评分解析失败：")


def test_grader_passes_explicit_connection_generation_and_effective_model(grading):
    state, grader, _ = grading
    configuration = ResultGraderConfig(
        model="openai-api/vendor/other-grader",
        base_url="https://other.invalid/v1",
        api_key_env="EVAL_TEST_GRADER_KEY",
        temperature=0.23,
        max_tokens=37,
        timeout_s=13,
        thinking=False,
    )

    result = grade(state, configuration)

    options = grader.models[0]
    assert options["model"] == configuration.model == result.metadata["model"]
    assert options["base_url"] == configuration.base_url
    assert options["api_key"] == "fake-key-for-test"
    generation = options["config"]
    assert (generation.temperature, generation.max_tokens, generation.timeout) == (0.23, 37, 13)
    assert generation.extra_body == {"thinking": {"type": "disabled"}}


def test_grader_requires_the_named_key_without_leaking_values(grading, monkeypatch):
    state, grader, _ = grading
    monkeypatch.delenv("EVAL_TEST_GRADER_KEY")

    with pytest.raises(ValueError, match="EVAL_TEST_GRADER_KEY") as error:
        grade(state)

    assert "fake-key-for-test" not in str(error.value)
