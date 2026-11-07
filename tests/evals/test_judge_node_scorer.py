"""Usage examples for judge-node decision scores and grouped error rates."""

from deepeval.test_case import LLMTestCase

from evals.common.node_case import NodeModelOutput
from evals.judge_node.scorer import (
    DecisionMatch,
    JudgeObservation,
    score_output,
    summarize,
)


def test_decision_match_scores_an_exact_frozen_decision() -> None:
    metric = DecisionMatch()
    test_case = LLMTestCase(
        name="judge_match",
        input="Frozen judge prompt",
        actual_output=NodeModelOutput(decision="continue").model_dump_json(),
        expected_output=(
            '{"expected_decision":"continue","error_type":"correct","basis":"RAM evidence"}'
        ),
    )

    score = metric.measure(test_case)

    assert score == 1.0
    assert metric.is_successful() is True


def test_judge_summary_reports_false_and_missed_achieved_rates_by_layer() -> None:
    observations = [
        JudgeObservation(
            case_id="negative",
            model="model-a",
            layer="task",
            expected_decision="continue",
            decision="achieved",
            score=0.0,
            parse_failure=False,
        ),
        JudgeObservation(
            case_id="positive-missed",
            model="model-a",
            layer="task",
            expected_decision="achieved",
            decision="continue",
            score=0.0,
            parse_failure=False,
        ),
        JudgeObservation(
            case_id="positive-hit",
            model="model-a",
            layer="run",
            expected_decision="achieved",
            decision="achieved",
            score=1.0,
            parse_failure=False,
        ),
    ]

    summary = summarize(observations)

    overall = summary.by_model[0]
    task = next(item for item in summary.by_model_and_layer if item.layer == "task")
    assert overall.decision_match == 1 / 3
    assert overall.false_achieved_rate == 1.0
    assert overall.missed_achieved_rate == 0.5
    assert task.false_achieved_rate == 1.0
    assert task.missed_achieved_rate == 1.0


def test_judge_parse_failure_is_a_failed_sample() -> None:
    result = score_output("not-json", '{"expected_decision":"continue"}')

    assert result.score == 0.0
    assert result.parse_failure is True
