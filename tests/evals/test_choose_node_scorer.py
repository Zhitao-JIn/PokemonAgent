"""Usage examples for the deterministic choose-node scorer."""

from deepeval.test_case import LLMTestCase

from evals.choose_node.scorer import RulePass
from evals.common.node_case import NodeModelOutput


def test_rule_pass_scores_actions_and_counts_parse_failures_separately() -> None:
    action_output = NodeModelOutput.model_validate(
        {"action": {"script": {"name": "walk_to", "args": {"x": 2, "y": 3}}, "sequence": []}}
    )
    metric = RulePass()
    passing_case = LLMTestCase(
        name="choose_pass",
        input="Frozen chooser prompt",
        actual_output=action_output.model_dump_json(),
        expected_output='{"rule":"forbid","patterns":[{"kind":"key","key":"a"}]}',
    )
    failure_case = LLMTestCase(
        name="choose_parse_failure",
        input="Frozen chooser prompt",
        actual_output=NodeModelOutput(
            error_type="ParseFailure", error="invalid action JSON", parse_failure=True
        ).model_dump_json(),
        expected_output='{"rule":"forbid","patterns":[{"kind":"key","key":"a"}]}',
    )

    pass_score = metric.measure(passing_case)
    failure_score = metric.measure(failure_case)

    assert pass_score == 1.0
    assert failure_score == 0.0
    assert metric.parse_failure_count == 1
