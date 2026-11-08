"""Run frozen choose-node cases through the production brain provider."""

from __future__ import annotations

import argparse
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from deepeval.test_case import LLMTestCase
from pydantic import BaseModel, ConfigDict

from evals.choose_node.dataset import load_cases
from evals.choose_node.scorer import RulePass, score_output
from evals.common.brain_link import single_link_brain
from evals.common.node_case import ChooseLabel, NodeAction, NodeCase, NodeModelOutput
from evals.common.node_retry import with_parse_retries
from evals.common.run import run_evaluation
from pokemon_agent.brain.errors import AttemptFailed
from pokemon_agent.brain.interface import ScriptArg, ScriptSignature
from pokemon_agent.direct.brain_tool import BrainTool
from pokemon_agent.env import load_env_file
from pokemon_agent.settings import load_config
from pokemon_agent.world.scripts.catalog import script_entries

ModelInvoker = Callable[[NodeCase, str, bool], NodeModelOutput]


class ChooseObservation(BaseModel):
    """One case/model/repeat score used to build model summaries."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str
    model: str
    layer: Literal["task", "episode", "run"]
    repeat: int
    score: float
    parse_failure: bool


class ChooseCaseRate(BaseModel):
    """Repeated pass rate for one frozen case and model."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str
    model: str
    repeats: int
    passes: int
    rule_pass: float
    parse_failures: int


class ChooseGroupRate(BaseModel):
    """Aggregate rule_pass rate for one model and optional layer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model: str
    layer: Literal["task", "episode", "run"] | None
    cases: int
    passes: int
    rule_pass: float
    parse_failures: int


class ChooseSummary(BaseModel):
    """Choose rates by case/model and by model/layer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    by_case_model: list[ChooseCaseRate]
    by_model: list[ChooseGroupRate]
    by_model_and_layer: list[ChooseGroupRate]


class EvaluationBatch(BaseModel):
    """DeepEval cases, row scores, and deterministic choose summary."""

    model_config = ConfigDict(extra="forbid", frozen=True, arbitrary_types_allowed=True)

    test_cases: list[LLMTestCase]
    observations: list[ChooseObservation]
    summary: ChooseSummary


def _summary(observations: list[ChooseObservation]) -> ChooseSummary:
    by_case_model: dict[tuple[str, str], list[ChooseObservation]] = defaultdict(list)
    by_model: dict[str, list[ChooseObservation]] = defaultdict(list)
    by_model_layer: dict[tuple[str, str], list[ChooseObservation]] = defaultdict(list)
    for item in observations:
        by_case_model[(item.case_id, item.model)].append(item)
        by_model[item.model].append(item)
        by_model_layer[(item.model, item.layer)].append(item)
    case_rates = [
        ChooseCaseRate(
            case_id=case_id,
            model=model,
            repeats=len(rows),
            passes=sum(row.score == 1.0 for row in rows),
            rule_pass=sum(row.score for row in rows) / len(rows),
            parse_failures=sum(row.parse_failure for row in rows),
        )
        for (case_id, model), rows in sorted(by_case_model.items())
    ]
    model_rates = [_group_rate(model, None, rows) for model, rows in sorted(by_model.items())]
    layer_rates = [
        _group_rate(model, layer, rows) for (model, layer), rows in sorted(by_model_layer.items())
    ]
    return ChooseSummary(
        by_case_model=case_rates,
        by_model=model_rates,
        by_model_and_layer=layer_rates,
    )


def _group_rate(model: str, layer: str | None, rows: list[ChooseObservation]) -> ChooseGroupRate:
    passed = sum(row.score == 1.0 for row in rows)
    return ChooseGroupRate(
        model=model,
        layer=layer,
        cases=len(rows),
        passes=passed,
        rule_pass=passed / len(rows) if rows else 0.0,
        parse_failures=sum(row.parse_failure for row in rows),
    )


def run_cases(
    cases: list[NodeCase],
    models: list[str],
    repeat: int,
    thinking: bool,
    thinking_models: list[str],
    invoke: ModelInvoker,
) -> EvaluationBatch:
    """Call one injected model per case/model/repeat and build scores and summary."""
    assert cases, "run_cases() requires at least one confirmed choose case"
    assert models, "run_cases() requires at least one model"
    assert repeat > 0, "run_cases() requires repeat >= 1"
    test_cases: list[LLMTestCase] = []
    observations: list[ChooseObservation] = []
    for case in cases:
        assert case.node == "choose", f"choose runner received {case.node!r} case"
        assert case.label_review.status == "confirmed", "choose runner requires reviewed cases"
        case.assert_prompt_is_unleaked()
        assert isinstance(case.label, ChooseLabel), "choose case must carry ChooseLabel"
        expected = case.label.model_dump_json()
        for model in models:
            enabled = thinking or model in thinking_models
            for repetition in range(1, repeat + 1):
                output = invoke(case, model, enabled)
                actual = output.model_dump_json()
                score = score_output(actual, expected)
                name = f"{case.case_id}__{model}__{repetition}"
                test_cases.append(
                    LLMTestCase(
                        name=name,
                        input=case.prompt.text,
                        actual_output=actual,
                        expected_output=expected,
                    )
                )
                observations.append(
                    ChooseObservation(
                        case_id=case.case_id,
                        model=model,
                        layer=case.layer,
                        repeat=repetition,
                        score=score.score,
                        parse_failure=score.parse_failure,
                    )
                )
    return EvaluationBatch(
        test_cases=test_cases,
        observations=observations,
        summary=_summary(observations),
    )


def _signatures(scene: str | None) -> list[ScriptSignature]:
    entries = script_entries(scene or "walk")
    return [
        ScriptSignature(
            name=entry.name,
            params=[
                ScriptArg(name=param.name, type=param.type, required=param.default is None)
                for param in entry.params
            ],
        )
        for entry in entries
    ]


def _failed_output(exc: AttemptFailed) -> NodeModelOutput:
    call = exc.call
    error_type = call.error_kind or type(exc).__name__
    return NodeModelOutput(
        error_type=error_type,
        error=call.error or str(exc),
        parse_failure=error_type in {"ParseFailure", "IllegalAction", "OutputTruncated"},
    )


def _cached_invoker() -> ModelInvoker:
    cache: dict[tuple[str, bool], BrainTool] = {}

    def invoke(case: NodeCase, model: str, thinking: bool) -> NodeModelOutput:
        key = (model, thinking)
        if key not in cache:
            cache[key] = single_link_brain("text", model, thinking=thinking)
        brain = cache[key].chooser._brain
        try:
            result = brain.choose(
                prompt=case.prompt.text,
                keys=case.keys,
                images=case.images,
                scripts=_signatures(case.scene),
            )
        except AttemptFailed as exc:
            return _failed_output(exc)
        return NodeModelOutput(
            action=NodeAction.model_validate(result.action.model_dump(mode="json"))
        )

    return invoke


def _default_model() -> str:
    return load_config().config.models.text.model


def _output_directory(task: str, requested: str | None) -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    return requested or str(Path(".tmp") / f"{task}_{timestamp}")


def main() -> int:
    """Load confirmed cases, call selected models, and write DeepEval results."""
    parser = argparse.ArgumentParser(description="Frozen choose-node DeepEval cases")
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
        parser.error("choose_node dataset contains no confirmed cases")
    models = list(dict.fromkeys(arguments.model or [_default_model()]))
    output = _output_directory("choose_node", arguments.output)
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
        metrics=[RulePass()],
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
