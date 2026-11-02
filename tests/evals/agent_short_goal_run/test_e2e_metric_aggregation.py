"""End-to-end metrics keep unknown runs out of denominators and pool act-level ratios."""

from inspect_ai.scorer import CORRECT, INCORRECT, NOANSWER, SampleScore, Score

from evals.agent_short_goal_run.scorer.e2e_metrics import (
    RUNNER_NO_OUTPUT,
    TIMEOUT_INVALID,
    classify_run_status,
    end_to_end_evaluable_runs,
    end_to_end_unjudgeable_runs,
    expected_run_count,
    expected_task_count,
    ineffective_repeat_rate,
    mean_act_count,
    mean_recorded_cost,
    mean_total_tokens,
    pass_at_k_rate,
    pass_at_k_tasks,
    redline_assessable_task_count,
    redline_violation_rate,
    redline_violation_task_count,
    repeat_rate_action_count,
    repeated_act_count,
    replicate_count,
    replicate_coverage_rate,
    scored_run_count,
    status_error_runs,
    status_invalid_runs,
    status_timeout_runs,
    status_unknown_runs,
    task_macro_mean_act_count,
    task_macro_mean_recorded_cost,
    token_usage_incomplete_runs,
    token_usage_measured_runs,
)


def sample_score(sample_id: str, value: str, **measurements: object) -> SampleScore:
    return SampleScore(
        sample_id=sample_id,
        score=Score(
            value=value,
            metadata={"sample_id": sample_id, "e2e_metrics": measurements},
        ),
    )


def replicate_score(
    sample_id: str,
    epoch: int,
    success: bool | None,
    sample_ids: list[str],
    run_status: str | None = None,
) -> SampleScore:
    return SampleScore(
        sample_id=sample_id,
        score=Score(
            value="C" if success is True else "N" if success is None else "I",
            metadata={
                "sample_id": sample_id,
                "epoch": epoch,
                "k": 3,
                "sample_ids": sample_ids,
                "e2e_metrics": {
                    "success": success,
                    "run_status": run_status or ("unknown" if success is None else "ok"),
                },
            },
        ),
    )


def test_evaluable_and_unjudgeable_run_counts_are_reported_separately():
    scores = [
        sample_score("success", CORRECT, success=True, redline_violation=False),
        sample_score("redline", INCORRECT, success=False, redline_violation=True),
        sample_score("unknown", NOANSWER, success=None, redline_violation=None),
    ]

    assert end_to_end_evaluable_runs()(scores) == 2
    assert end_to_end_unjudgeable_runs()(scores) == 1
    assert redline_violation_rate()(scores) == 0.5


def test_repeat_rate_pools_act_counts_and_token_total_excludes_incomplete_usage():
    scores = [
        sample_score(
            "a",
            CORRECT,
            repeated_act_count=2,
            repeat_action_count=4,
            total_tokens=120,
            token_usage_complete=True,
        ),
        sample_score(
            "b",
            INCORRECT,
            repeated_act_count=0,
            repeat_action_count=2,
            total_tokens=None,
            token_usage_complete=False,
        ),
    ]

    assert ineffective_repeat_rate()(scores) == 2 / 6
    assert repeated_act_count()(scores) == 2
    assert repeat_rate_action_count()(scores) == 6
    assert mean_total_tokens()(scores) == 120
    assert token_usage_measured_runs()(scores) == 1
    assert token_usage_incomplete_runs()(scores) == 1


def test_pass_at_k_groups_replicates_and_counts_unknown_as_non_pass():
    sample_ids = ["stable", "flaky", "unknown", "all_unknown"]
    scores = [
        replicate_score("stable", 1, True, sample_ids),
        replicate_score("stable", 2, True, sample_ids),
        replicate_score("stable", 3, True, sample_ids),
        replicate_score("flaky", 1, True, sample_ids),
        replicate_score("flaky", 2, False, sample_ids),
        replicate_score("flaky", 3, True, sample_ids),
        replicate_score("unknown", 1, None, sample_ids),
        replicate_score("unknown", 2, True, sample_ids),
        replicate_score("unknown", 3, True, sample_ids),
        replicate_score("all_unknown", 1, None, sample_ids),
        replicate_score("all_unknown", 2, None, sample_ids),
        replicate_score("all_unknown", 3, None, sample_ids),
    ]

    assert pass_at_k_rate()(scores) == 3 / 4
    assert pass_at_k_tasks()(scores) == 3
    assert replicate_count()(scores) == 3
    assert replicate_coverage_rate()(scores) == 1


def test_metrics_flatten_all_times_from_one_task_score():
    score = SampleScore(
        sample_id="task-a",
        score=Score(
            value=CORRECT,
            metadata={
                "sample_id": "task-a",
                "times": 3,
                "sample_ids": ["task-a"],
                "attempts": [
                    {
                        "time_index": 1,
                        "e2e_metrics": {"success": True, "run_status": "ok", "act_count": 2},
                    },
                    {
                        "time_index": 2,
                        "e2e_metrics": {"success": False, "run_status": "ok", "act_count": 4},
                    },
                    {
                        "time_index": 3,
                        "e2e_metrics": {
                            "success": None,
                            "run_status": "timeout",
                            "act_count": None,
                        },
                    },
                ],
            },
        ),
    )

    assert pass_at_k_rate()([score]) == 1
    assert expected_run_count()([score]) == 3
    assert end_to_end_evaluable_runs()([score]) == 2
    assert status_timeout_runs()([score]) == 1
    assert mean_act_count()([score]) == 3
    assert task_macro_mean_act_count()([score]) == 3


def test_missing_replicate_counts_as_non_pass_and_reduces_coverage():
    sample_ids = ["complete", "missing"]
    scores = [
        replicate_score("complete", 1, True, sample_ids),
        replicate_score("complete", 2, True, sample_ids),
        replicate_score("complete", 3, True, sample_ids),
        replicate_score("missing", 1, True, sample_ids),
    ]

    assert pass_at_k_rate()(scores) == 1
    assert pass_at_k_tasks()(scores) == 2
    assert replicate_coverage_rate()(scores) == 4 / 6


def test_pass_at_one_is_the_single_run_task_success_rate():
    sample_ids = ["pass", "fail", "unknown"]
    scores = [
        replicate_score("pass", 1, True, sample_ids),
        replicate_score("fail", 1, False, sample_ids),
        replicate_score("unknown", 1, None, sample_ids),
    ]

    assert pass_at_k_rate()(scores) == 1 / 3
    assert pass_at_k_tasks()(scores) == 1


def test_error_run_with_mechanical_success_is_non_pass_for_pass_at_k():
    scores = [
        replicate_score("task", 1, True, ["task"], run_status="error"),
        replicate_score("task", 2, False, ["task"]),
        replicate_score("task", 3, None, ["task"], run_status="timeout"),
    ]

    assert pass_at_k_rate()(scores) == 0
    assert pass_at_k_tasks()(scores) == 0


def test_run_status_priority_is_exclusive_and_keeps_verdict_untouched():
    assert classify_run_status(invalid=TIMEOUT_INVALID, error="x", success=None) == "timeout"
    assert classify_run_status(invalid="", error="boom", success=True) == "error"
    assert classify_run_status(invalid=RUNNER_NO_OUTPUT, error="", success=None) == "error"
    start_check = "S1（check）：bad start"
    assert classify_run_status(invalid=start_check, error="", success=None) == "invalid"
    assert classify_run_status(invalid="", error="", success=None) == "unknown"
    assert classify_run_status(invalid="", error="", success=False) == "ok"


def test_missing_worker_output_is_classified_as_error(tmp_path):
    from evals.agent_short_goal_run.solver.run_process import _read_attempt

    attempt = _read_attempt(
        time_index=1,
        work=tmp_path / "missing",
        run_id="eval-demo#t1",
        backend="local",
    )

    assert attempt.invalid == RUNNER_NO_OUTPUT
    assert (
        classify_run_status(invalid=attempt.invalid, error=attempt.error, success=None) == "error"
    )


def test_status_counts_share_the_scored_run_denominator():
    scores = [
        sample_score("a", NOANSWER, success=None, run_status="timeout"),
        sample_score("b", NOANSWER, success=None, run_status="error"),
        sample_score("c", NOANSWER, success=None, run_status="invalid"),
        sample_score("d", NOANSWER, success=None, run_status="unknown"),
        sample_score("e", CORRECT, success=True, run_status="ok"),
    ]

    assert scored_run_count()(scores) == 5
    assert status_timeout_runs()(scores) == 1
    assert status_error_runs()(scores) == 1
    assert status_invalid_runs()(scores) == 1
    assert status_unknown_runs()(scores) == 1


def test_task_macro_mean_gives_each_task_equal_weight():
    scores = [
        sample_score("a", CORRECT, success=True, act_count=10),
        sample_score("a", CORRECT, success=True, act_count=10),
        sample_score("a", CORRECT, success=True, act_count=10),
        sample_score("b", INCORRECT, success=False, act_count=40),
    ]

    assert mean_act_count()(scores) == 70 / 4
    assert task_macro_mean_act_count()(scores) == 25


def test_redline_task_counts_are_separate_from_run_counts():
    scores = [
        sample_score("a", INCORRECT, success=False, redline_violation=True),
        sample_score("a", INCORRECT, success=False, redline_violation=True),
        sample_score("b", CORRECT, success=True, redline_violation=False),
        sample_score("c", NOANSWER, success=None, redline_violation=None),
    ]

    assert redline_violation_task_count()(scores) == 1
    assert redline_assessable_task_count()(scores) == 2
    assert redline_violation_rate()(scores) == 2 / 3


def test_expected_task_count_includes_tasks_with_no_run():
    sample_ids = ["a", "b", "c"]
    scores = [replicate_score("a", 1, True, sample_ids)]

    assert expected_task_count()(scores) == 3
    assert expected_run_count()(scores) == 9


def test_run_and_task_macro_cost_means_use_their_respective_units():
    scores = [
        sample_score("a", CORRECT, recorded_cost=1.0),
        sample_score("a", CORRECT, recorded_cost=3.0),
        sample_score("b", INCORRECT, recorded_cost=10.0),
    ]

    assert mean_recorded_cost()(scores) == 14 / 3
    assert task_macro_mean_recorded_cost()(scores) == 6.0
