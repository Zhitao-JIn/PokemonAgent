"""Usage examples for retrying parse failures in the frozen node evaluations."""

from __future__ import annotations

import json

import pytest

from evals.common.node_case import NodeCase, NodeModelOutput
from evals.common.node_freeze import VERSION
from evals.common.node_retry import with_parse_retries
from evals.judge_node.__main__ import run_cases
from evals.judge_node.dataset import load_cases
from evals.judge_node.dataset.build.freeze import DATASET_DIR

PARSE_FAILURE = NodeModelOutput(error_type="ParseFailure", error="bad json", parse_failure=True)
GOOD = NodeModelOutput(decision="continue")


def _scripted(outputs: list[NodeModelOutput]):
    calls: list[str] = []

    def invoke(case: NodeCase, model: str, thinking: bool) -> NodeModelOutput:
        calls.append(case.case_id)
        return outputs[min(len(calls), len(outputs)) - 1]

    return invoke, calls


def test_parse_failure_is_retried_and_the_successful_attempt_is_scored() -> None:
    cases = load_cases(DATASET_DIR / VERSION)[:1]
    invoke, calls = _scripted([PARSE_FAILURE, PARSE_FAILURE, GOOD])

    batch = run_cases(cases, ["stub"], 1, False, [], with_parse_retries(invoke, 2))

    output = json.loads(batch.test_cases[0].actual_output)
    assert (output["decision"], output["attempts"], len(calls)) == ("continue", 3, 3)
    assert batch.observations[0].parse_failure is False


def test_exhausted_retries_still_count_as_a_parse_failure() -> None:
    cases = load_cases(DATASET_DIR / VERSION)[:1]
    invoke, calls = _scripted([PARSE_FAILURE])

    batch = run_cases(cases, ["stub"], 1, False, [], with_parse_retries(invoke, 1))

    assert len(calls) == 2
    assert batch.observations[0].parse_failure is True
    assert json.loads(batch.test_cases[0].actual_output)["attempts"] == 2


def test_clean_output_is_not_called_again_and_negative_retries_are_rejected() -> None:
    cases = load_cases(DATASET_DIR / VERSION)[:1]
    invoke, calls = _scripted([GOOD])

    run_cases(cases, ["stub"], 1, False, [], with_parse_retries(invoke, 5))

    assert len(calls) == 1
    with pytest.raises(AssertionError):
        with_parse_retries(invoke, -1)
