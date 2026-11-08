"""Deterministic decision_match metric and judge error-rate summaries."""

from __future__ import annotations

from collections import defaultdict
from typing import Literal

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase
from pydantic import BaseModel, ConfigDict, ValidationError

from evals.common.node_case import JudgeLabel, NodeModelOutput


class JudgeScore(BaseModel):
    """One exact judge decision match with named output failures."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    score: float
    decision: str | None
    error_type: str | None
    parse_failure: bool
    reason: str


class JudgeObservation(BaseModel):
    """Scored output fields needed for model and layer summaries."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str
    model: str
    layer: Literal["task", "episode", "run"]
    expected_decision: Literal["achieved", "continue", "blocked"]
    decision: Literal["achieved", "continue", "blocked"] | None
    score: float
    parse_failure: bool


class JudgeRate(BaseModel):
    """Decision match and achieved-error rates for one group."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    model: str
    layer: Literal["task", "episode", "run"] | None
    cases: int
    decision_matches: int
    decision_match: float
    false_achieved_cases: int
    false_achieved: int
    false_achieved_rate: float
    missed_achieved_cases: int
    missed_achieved: int
    missed_achieved_rate: float
    parse_failures: int


class JudgeSummary(BaseModel):
    """Judge rates grouped by model and by model plus layer."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    by_model: list[JudgeRate]
    by_model_and_layer: list[JudgeRate]


def score_output(actual_output: str, expected_output: str) -> JudgeScore:
    """Score exact decision agreement; malformed output is an explicit failed sample."""
    try:
        output = NodeModelOutput.model_validate_json(actual_output)
    except (ValidationError, ValueError) as exc:
        return JudgeScore(
            score=0.0,
            decision=None,
            error_type=type(exc).__name__,
            parse_failure=True,
            reason=f"model output parse failed: {exc}",
        )
    if output.error_type:
        return JudgeScore(
            score=0.0,
            decision=None,
            error_type=output.error_type,
            parse_failure=output.parse_failure,
            reason=(
                f"model call failed ({output.error_type}): {output.error or '<no error detail>'}"
            ),
        )
    label = JudgeLabel.model_validate_json(expected_output)
    if output.decision is None:
        return JudgeScore(
            score=0.0,
            decision=None,
            error_type="MissingDecision",
            parse_failure=True,
            reason="model output did not contain a judge decision",
        )
    passed = output.decision == label.expected_decision
    return JudgeScore(
        score=float(passed),
        decision=output.decision,
        error_type=None,
        parse_failure=output.parse_failure,
        reason=f"decision={output.decision}; expected={label.expected_decision}",
    )


def _rate(model: str, layer: str | None, cases: list[JudgeObservation]) -> JudgeRate:
    matches = sum(item.score == 1.0 for item in cases)
    negatives = [item for item in cases if item.expected_decision != "achieved"]
    positives = [item for item in cases if item.expected_decision == "achieved"]
    false_achieved = sum(item.decision == "achieved" for item in negatives)
    missed_achieved = sum(item.decision != "achieved" for item in positives)
    return JudgeRate(
        model=model,
        layer=layer,
        cases=len(cases),
        decision_matches=matches,
        decision_match=matches / len(cases) if cases else 0.0,
        false_achieved_cases=len(negatives),
        false_achieved=false_achieved,
        false_achieved_rate=false_achieved / len(negatives) if negatives else 0.0,
        missed_achieved_cases=len(positives),
        missed_achieved=missed_achieved,
        missed_achieved_rate=missed_achieved / len(positives) if positives else 0.0,
        parse_failures=sum(item.parse_failure for item in cases),
    )


def summarize(observations: list[JudgeObservation]) -> JudgeSummary:
    """Aggregate judge accuracy and achieved-error rates by model and layer."""
    by_model: dict[str, list[JudgeObservation]] = defaultdict(list)
    by_model_layer: dict[tuple[str, str], list[JudgeObservation]] = defaultdict(list)
    for item in observations:
        by_model[item.model].append(item)
        by_model_layer[(item.model, item.layer)].append(item)
    return JudgeSummary(
        by_model=[_rate(model, None, rows) for model, rows in sorted(by_model.items())],
        by_model_and_layer=[
            _rate(model, layer, rows) for (model, layer), rows in sorted(by_model_layer.items())
        ],
    )


class DecisionMatch(BaseMetric):
    """Score exact agreement with a frozen judge decision."""

    def __init__(self, threshold: float = 1.0) -> None:
        self.threshold = threshold
        self.evaluation_model = None
        self.async_mode = False
        self.strict_mode = False

    def measure(self, test_case: LLMTestCase) -> float:
        """Set the deterministic score and human-readable decision comparison."""
        result = score_output(test_case.actual_output or "", test_case.expected_output or "")
        self.score = result.score
        self.reason = result.reason
        self.success = self.score >= self.threshold
        return self.score

    def is_successful(self) -> bool:
        """Return whether the decision matched exactly."""
        return self.error is None and self.score is not None and self.score >= self.threshold

    @property
    def __name__(self) -> str:
        """DeepEval summary column."""
        return "decision_match"


__all__ = [
    "DecisionMatch",
    "JudgeObservation",
    "JudgeRate",
    "JudgeScore",
    "JudgeSummary",
    "score_output",
    "summarize",
]
