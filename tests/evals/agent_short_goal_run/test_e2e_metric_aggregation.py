"""End-to-end metrics keep unknown runs out of denominators and pool act-level ratios."""

from inspect_ai.scorer import CORRECT, INCORRECT, NOANSWER, SampleScore, Score

from evals.agent_short_goal_run.scorer.e2e_metrics import (
    end_to_end_evaluable_runs,
    end_to_end_unjudgeable_runs,
    ineffective_repeat_rate,
    mean_total_tokens,
    pass_at_k_rate,
    pass_at_k_tasks,
    redline_violation_rate,
    repeat_rate_action_count,
    repeated_act_count,
    replicate_count,
    replicate_coverage_rate,
    token_usage_incomplete_runs,
    token_usage_measured_runs,
)


def sample_score(sample_id: str, value: str, **measurements: object) -> SampleScore:
    return SampleScore(
        sample_id=sample_id,
        score=Score(value=value, metadata={"e2e_metrics": measurements}),
    )


def replicate_score(
    sample_id: str, epoch: int, success: bool | None, sample_ids: list[str]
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
                "e2e_metrics": {"success": success},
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
