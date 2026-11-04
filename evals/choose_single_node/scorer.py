"""Deterministic checks for the frozen bounce rejection chooser node."""

import json

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase


class RejectionRecovery(BaseMetric):
    """Pass when the chooser routes to one of the reported visible grass tiles."""

    def __init__(self, threshold: float = 1.0) -> None:
        self.threshold = threshold
        self.evaluation_model = None
        self.async_mode = False
        self.strict_mode = False

    def measure(self, test_case: LLMTestCase) -> float:
        """Score the chosen script and destination against the fixture label."""
        actual = json.loads(test_case.actual_output)
        expected = json.loads(test_case.expected_output)
        action = actual.get("action", {})
        script = action.get("script") or {}
        args = script.get("args", {})
        target = [args.get("x"), args.get("y")]
        passed = (
            script.get("name") == expected["action"] and target in expected["target_coordinates"]
        )
        self.score = 1.0 if passed else 0.0
        self.reason = f"action={script.get('name')} target={target}; expected visible grass target"
        self.success = self.score >= self.threshold
        return self.score

    def is_successful(self) -> bool:
        """Return whether the deterministic target check passed."""
        return self.error is None and self.score is not None and self.score >= self.threshold

    @property
    def __name__(self) -> str:
        """DeepEval summary column."""
        return "rejection_recovery"
