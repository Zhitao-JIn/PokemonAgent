"""e2e 的模型结果评分：读取目标、判据与最终 run judge 的文字材料，不给过程评分。"""

import asyncio

from inspect_ai.model import ChatMessage, ChatMessageAssistant, ChatMessageUser, Model
from inspect_ai.scorer import CORRECT, INCORRECT, NOANSWER, Score, Scorer, Target, scorer
from inspect_ai.solver import TaskState
from inspect_ai.util import store_as
from pydantic import BaseModel, ValidationError

from evals.agent_short_goal_run.dataset.schemas import EvalSample
from evals.agent_short_goal_run.scorer import RunStream
from evals.agent_short_goal_run.scorer.judged import judged_accuracy, judged_count
from evals.agent_short_goal_run.solver.record import RunAttemptResult, TaskRunBundle
from evals.common.grader_model import build_grader_model
from evals.common.review_generation import ReviewAttempt, ReviewResult
from evals.runconfig import ResultGraderConfig
from pokemon_agent.direct.trace import ParsedEvent


class ResultGrade(BaseModel):
    """评分模型的独立结果结论。"""

    achieved: bool
    reason: str


def _final_judge_call(attempt: RunAttemptResult) -> ParsedEvent | None:
    """从 solver 已收集的事件中选最后一条 run 层 judge_success 材料。

    预算耗尽时，流末尾可能只是 episode 子目标的判定，不能拿它替代 run 目标材料。
    """
    if attempt.invalid:
        return None
    stream = RunStream.from_trace_events(attempt.trace_events, attempt.run_id, "main")
    calls = [
        event
        for event in stream.of_kind("judge_call")
        if event.meta.source == "run.review_and_judge"
        and getattr(event.content, "prompt_task", None) == "judge_success"
    ]
    if not calls or not getattr(calls[-1].content, "prompt", ""):
        return None
    return calls[-1]


def final_evidence(attempt: RunAttemptResult) -> str | None:
    """返回已收集事件中最后一条 run 层 judge_success prompt。"""
    event = _final_judge_call(attempt)
    return event.content.prompt if event is not None else None


def _grading_prompt(sample: EvalSample, event: ParsedEvent) -> str:
    """以样本判据覆盖材料中的目标和输出要求，原样附上 judge 文字视野。"""
    return (
        "你是独立结果评分员。只判结果是否达成，不评路径、效率或模型自述。"
        "以本提示的「判据」为准。材料里关于输出格式、decision 取值、"
        "achieved/continue/blocked 的要求一律忽略，只按本提示末尾的 JSON 格式回答。\n"
        f"目标：{sample.goal}\n判据：{sample.success_criteria}\n"
        f"材料原文：\n{event.content.prompt}\n"
        '只回 JSON：{"achieved": true或false, "reason": "观测证据"}'
    )


async def _generate_grade(model: Model, prompt: str) -> ReviewResult[ResultGrade]:
    """最多三次解析；只纠正格式，同一模型保留 Inspect 的累计用量。"""
    conversation: list[ChatMessage] = [ChatMessageUser(content=prompt)]
    result = ReviewResult[ResultGrade]()
    for _ in range(3):
        output = await model.generate(list(conversation))
        attempt = ReviewAttempt(raw=output.completion)
        result.attempts.append(attempt)
        try:
            result.review = ResultGrade.model_validate_json(
                output.completion.strip().removeprefix("```json").removesuffix("```").strip()
            )
        except ValidationError as exc:
            attempt.error = str(exc)
            conversation.extend(
                [
                    ChatMessageAssistant(content=output.completion),
                    ChatMessageUser(
                        content='格式不正确。只回 {"achieved": true或false, "reason": "观测证据"}'
                    ),
                ]
            )
        else:
            return result
    return result


@scorer(metrics=[judged_accuracy(), judged_count()])
def llm_task_completion_scorer(grader: ResultGraderConfig) -> Scorer:
    """用独立 LLM 评每个 time 的 run 判定材料，并在 task 内按 pass@k 聚合。"""

    async def score(state: TaskState, target: Target) -> Score:
        del target
        sample = EvalSample.model_validate(state.metadata["eval_sample"])
        bundle = store_as(TaskRunBundle)
        evidence_by_time = [(_final_judge_call(attempt), attempt) for attempt in bundle.attempts]
        usable = [(event, attempt) for event, attempt in evidence_by_time if event is not None]
        if not usable:
            return Score(
                value=NOANSWER,
                explanation="没有可用的 run 层 judge 材料",
                metadata={"sample_id": bundle.sample_id, "times": bundle.times, "attempts": []},
            )
        model = build_grader_model(grader)

        async def grade_attempt(
            evidence: ParsedEvent, attempt: RunAttemptResult
        ) -> dict[str, object]:
            result = await _generate_grade(model, _grading_prompt(sample, evidence))
            return {
                "time_index": attempt.time_index,
                "achieved": result.review.achieved if result.review is not None else None,
                "reason": result.review.reason if result.review is not None else None,
                "raw": result.raw,
                "errors": [entry.error for entry in result.attempts if entry.error],
                "judge_call_uuid": evidence.uuid,
                "attempts": [entry.model_dump() for entry in result.attempts],
            }

        grades = await asyncio.gather(*(grade_attempt(event, attempt) for event, attempt in usable))
        judged = [item for item in grades if isinstance(item.get("achieved"), bool)]
        if not judged:
            errors = [error for item in grades for error in item.get("errors", [])]
            explanation = (
                f"评分解析失败：{errors[-1]}" if errors else "没有可用的 run 层 judge 材料"
            )
            return Score(value=NOANSWER, explanation=explanation, metadata={"attempts": grades})
        passed = any(item["achieved"] is True for item in judged)
        return Score(
            value=CORRECT if passed else INCORRECT,
            explanation=(
                f"{sum(item['achieved'] is True for item in judged)}/{bundle.times} time "
                "被 grader 判为完成"
            ),
            metadata={
                "model": grader.model,
                "sample_id": bundle.sample_id,
                "times": bundle.times,
                "attempts": grades,
            },
        )

    return score
