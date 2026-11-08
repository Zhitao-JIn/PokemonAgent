"""Deterministic rule_pass DeepEval metric and parse-failure accounting."""

from __future__ import annotations

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase
from pydantic import BaseModel, ConfigDict, ValidationError

from evals.common.node_case import ChooseLabel, NodeAction, NodeModelOutput

from .rules import evaluate_rule


class ChooseScore(BaseModel):
    """One deterministic choose score and any parse or call failure details."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    score: float
    reason: str
    parse_failure: bool
    error_type: str | None


def _action_result(actual_output: str) -> tuple[NodeAction | None, str | None, str, bool]:
    try:
        output = NodeModelOutput.model_validate_json(actual_output)
    except (ValidationError, ValueError) as exc:
        return None, type(exc).__name__, str(exc), True
    return output.action, output.error_type, output.error or "", output.parse_failure


def score_output(actual_output: str, expected_output: str) -> ChooseScore:
    """Score a serialized model reply against its serialized ChooseLabel."""
    action, error_type, error, parse_failure = _action_result(actual_output)
    if error_type:
        return ChooseScore(
            score=0.0,
            reason=f"model call failed ({error_type}): {error or '<no error detail>'}",
            parse_failure=parse_failure,
            error_type=error_type,
        )
    if action is None:
        return ChooseScore(
            score=0.0,
            reason="model output did not contain a choose action",
            parse_failure=True,
            error_type="MissingAction",
        )
    label = ChooseLabel.model_validate_json(expected_output)
    passed, reason = evaluate_rule(action, label)
    return ChooseScore(
        score=float(passed),
        reason=reason,
        parse_failure=False,
        error_type=None,
    )


class RulePass(BaseMetric):
    """Score whether one choose action satisfies its deterministic bad-set rule."""

    def __init__(self, threshold: float = 1.0) -> None:
        self.threshold = threshold
        self.evaluation_model = None
        self.async_mode = False
        self.strict_mode = False
        self._parse_failure_cases: set[str] = set()

    def measure(self, test_case: LLMTestCase) -> float:
        """Set score, reason, success, and a distinct count of parse-failure cases."""
        result = score_output(test_case.actual_output or "", test_case.expected_output or "")
        if result.parse_failure:
            self._parse_failure_cases.add(test_case.name)
        self.score = result.score
        self.reason = result.reason
        self.success = self.score >= self.threshold
        return self.score

    def is_successful(self) -> bool:
        """Return whether the deterministic action rule passed."""
        return self.error is None and self.score is not None and self.score >= self.threshold

    @property
    def parse_failure_count(self) -> int:
        """Return the number of unique test cases with an output parse failure."""
        return len(self._parse_failure_cases)

    @property
    def __name__(self) -> str:
        """DeepEval summary column."""
        return "rule_pass"


__all__ = ["ChooseScore", "RulePass", "score_output"]
