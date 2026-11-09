"""Run frozen judge-node cases through the production brain provider."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from deepeval.test_case import LLMTestCase
from pydantic import BaseModel, ConfigDict

from evals.common.brain_link import single_link_brain
from evals.common.node_case import JudgeLabel, NodeCase, NodeModelOutput
from evals.common.node_retry import with_parse_retries
from evals.common.run import run_evaluation
from evals.judge_node.dataset import load_cases
from evals.judge_node.scorer import (
    DecisionMatch,
    JudgeObservation,
    JudgeSummary,
    score_output,
    summarize,
)
from pokemon_agent.brain.errors import AttemptFailed
from pokemon_agent.direct.brain_tool import BrainTool
from pokemon_agent.env import load_env_file
from pokemon_agent.settings import load_config

ModelInvoker = Callable[[NodeCase, str, bool], NodeModelOutput]


class EvaluationBatch(BaseModel):
    """DeepEval cases, row scores, and deterministic judge summary."""

    model_config = ConfigDict(extra="forbid", frozen=True, arbitrary_types_allowed=True)

    test_cases: list[LLMTestCase]
    observations: list[JudgeObservation]
    summary: JudgeSummary


def _evaluation_row(
    case: NodeCase,
    model: str,
    repetition: int,
    output: NodeModelOutput,
    label: JudgeLabel,
) -> tuple[LLMTestCase, JudgeObservation]:
    actual = output.model_dump_json()
    expected = label.model_dump_json()
    score = score_output(actual, expected)
    test_case = LLMTestCase(
        name=f"{case.case_id}__{model}__{repetition}",
        input=case.prompt.text,
        actual_output=actual,
        expected_output=expected,
    )
    observation = JudgeObservation(
        case_id=case.case_id,
        model=model,
        layer=case.layer,
        expected_decision=label.expected_decision,
        decision=score.decision,
        score=score.score,
        parse_failure=score.parse_failure,
    )
    return test_case, observation


def run_cases(
    cases: list[NodeCase],
    models: list[str],
    repeat: int,
    thinking: bool,
    thinking_models: list[str],
    invoke: ModelInvoker,
) -> EvaluationBatch:
    """Call one injected model per case/model/repeat and build scores and summary."""
    assert cases, "run_cases() requires at least one confirmed judge case"
    assert models, "run_cases() requires at least one model"
    assert repeat > 0, "run_cases() requires repeat >= 1"
    test_cases: list[LLMTestCase] = []
    observations: list[JudgeObservation] = []
    for case in cases:
        assert case.node == "judge", f"judge runner received {case.node!r} case"
        assert case.label_review.status == "confirmed", "judge runner requires reviewed cases"
        case.assert_prompt_is_unleaked()
        assert isinstance(case.label, JudgeLabel), "judge case must carry JudgeLabel"
        for model in models:
            enabled = thinking or model in thinking_models
            for repetition in range(1, repeat + 1):
                output = invoke(case, model, enabled)
                test_case, observation = _evaluation_row(
                    case, model, repetition, output, case.label
                )
                test_cases.append(test_case)
                observations.append(observation)
    return EvaluationBatch(
        test_cases=test_cases,
        observations=observations,
        summary=summarize(observations),
    )


def _failed_output(exc: AttemptFailed) -> NodeModelOutput:
    call = exc.call
    error_type = call.error_kind or type(exc).__name__
    return NodeModelOutput(
        error_type=error_type,
        error=call.error or str(exc),
        parse_failure=error_type == "ParseFailure",
    )


def _cached_invoker() -> ModelInvoker:
    cache: dict[tuple[str, bool], BrainTool] = {}

    def invoke(case: NodeCase, model: str, thinking: bool) -> NodeModelOutput:
        key = (model, thinking)
        if key not in cache:
            cache[key] = single_link_brain("judge", model, thinking=thinking)
        brain = cache[key].judger._brain
        try:
            result = brain.judge(
                prompt=case.prompt.text,
                goal="",
                history=[],
                images=case.images,
            )
        except AttemptFailed as exc:
            return _failed_output(exc)
        return NodeModelOutput(decision=result.decision)

    return invoke


def _default_model() -> str:
    return load_config().config.models.judge.model


def _output_directory(task: str, requested: str | None) -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    return requested or str(Path(".tmp") / f"{task}_{timestamp}")


def main() -> int:
    """Load confirmed cases, call selected models, and write DeepEval results."""
    parser = argparse.ArgumentParser(description="Frozen judge-node DeepEval cases")
    parser.add_argument("--model", action="append", help="Model name; repeat to compare models")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument(
        "--thinking", action=argparse.BooleanOptionalAction, default=False, help="Thinking mode"
    )
    parser.add_argument("--thinking-model", action="append", default=[])
    parser.add_argument("--output", help="DeepEval results directory")
    parser.add_argument("--parse-retries", type=int, default=2, help="Extra calls on parse failure")
    arguments = parser.parse_args()
    if arguments.repeat < 1:
        parser.error("--repeat must be greater than zero")
    if arguments.parse_retries < 0:
        parser.error("--parse-retries must not be negative")
    load_env_file()
    cases = load_cases()
    if not cases:
        parser.error("judge_node dataset contains no confirmed cases")
    models = list(dict.fromkeys(arguments.model or [_default_model()]))
    output = _output_directory("judge_node", arguments.output)
    batch = run_cases(
        cases,
        models,
        arguments.repeat,
        arguments.thinking,
        arguments.thinking_model,
        with_parse_retries(_cached_invoker(), arguments.parse_retries),
    )
    status = run_evaluation(
        test_cases=batch.test_cases,
        metrics=[DecisionMatch()],
        results_folder=output,
        hyperparameters={
            "cases": len(cases),
            "models": ",".join(models),
            "repeats_per_model": arguments.repeat,
            "thinking": ",".join(
                f"{model}:{str(arguments.thinking or model in arguments.thinking_model).lower()}"
                for model in models
            ),
        },
    )
    results = Path(output)
    results.mkdir(parents=True, exist_ok=True)
    (results / "summary.json").write_text(
        batch.summary.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    return status


if __name__ == "__main__":
    raise SystemExit(main())
