"""Baseline round aggregation keeps task, run, and red-line denominators explicit."""

import pytest

from evals.agent_short_goal_run.aggregate_rounds import (
    RunRow,
    across_rounds,
    overall_counts,
    row_from_metadata,
    summarize_round,
    summarize_rounds,
)

TASK_IDS = ("a", "b")


def _row(
    round_id: str,
    task_id: str,
    epoch: int,
    *,
    success: bool | None,
    redline: bool | None,
    status: str,
    act_count: float | None,
    cost: float | None,
) -> RunRow:
    metadata = {
        "sample_id": task_id,
        "epoch": epoch,
        "sample_ids": list(TASK_IDS),
        "e2e_metrics": {
            "success": success,
            "redline_violation": redline,
            "run_status": status,
            "act_count": act_count,
            "recorded_cost": cost,
        },
    }
    row = row_from_metadata(round_id, metadata)
    assert row is not None
    return row


def test_round_uses_pass_at_three_task_macro_and_explicit_redline_denominators():
    rows = [
        _row("r1", "a", 1, success=True, redline=True, status="ok", act_count=2, cost=0.2),
        _row("r1", "a", 2, success=False, redline=False, status="ok", act_count=4, cost=0.3),
        _row("r1", "a", 3, success=False, redline=None, status="error", act_count=6, cost=0.4),
        _row("r1", "b", 1, success=False, redline=False, status="timeout", act_count=10, cost=0.5),
        _row("r1", "b", 2, success=True, redline=False, status="unknown", act_count=20, cost=0.7),
        _row("r1", "b", 3, success=False, redline=False, status="ok", act_count=None, cost=None),
    ]

    summary = summarize_round("r1", rows, k=3)
    scalars = summary["scalars"]

    assert summary["tasks"] == {"a": True, "b": False}
    assert scalars["pass_at_k_macro"] == pytest.approx(0.5)
    assert scalars["run_pass_count"] == 1
    assert scalars["run_expected_count"] == 6
    assert scalars["redline.violation_task_count"] == 1
    assert scalars["redline.task_denominator"] == 2
    assert scalars["redline.violation_run_count"] == 1
    assert scalars["redline.run_denominator"] == 6
    assert scalars["status.error_count"] == 1
    assert scalars["status.timeout_count"] == 1
    assert scalars["status.unknown_count"] == 1
    assert scalars["run_mean.act_count"] == pytest.approx(8.4)
    assert scalars["task_macro_mean.act_count"] == pytest.approx(9.5)
    assert scalars["run_mean.recorded_cost"] == pytest.approx(0.42)
    assert scalars["task_macro_mean.recorded_cost"] == pytest.approx(0.45)


def test_three_round_report_includes_mean_sample_stdev_and_range():
    rounds = []
    pass_patterns = ((True, False), (False, True), (True, True))
    for round_index, pattern in enumerate(pass_patterns, start=1):
        rows = []
        for task_id, passed in zip(TASK_IDS, pattern, strict=True):
            for epoch in range(1, 4):
                rows.append(
                    _row(
                        f"r{round_index}",
                        task_id,
                        epoch,
                        success=passed and epoch == 1,
                        redline=task_id == "a" and round_index == 2 and epoch == 1,
                        status="ok",
                        act_count=float(epoch),
                        cost=None,
                    )
                )
        rounds.append(summarize_round(f"r{round_index}", rows, k=3))

    result = across_rounds(rounds)["pass_at_k_macro"]

    assert result["values"] == [0.5, 0.5, 1.0]
    assert result["mean"] == pytest.approx(2 / 3)
    assert result["stdev_sample"] == pytest.approx((1 / 12) ** 0.5)
    assert result["range"] == pytest.approx(0.5)

    overall = overall_counts(rounds)
    assert overall["task_denominator"] == 2
    assert overall["run_denominator"] == 18
    assert overall["redline.violation_task_count_any_round"] == 1
    assert overall["redline.violation_run_count_total"] == 1


def test_public_round_interface_loads_three_rounds_and_returns_complete_report(monkeypatch):
    def fake_load(round_id: str, location: str) -> list[RunRow]:
        return [
            _row(
                round_id,
                task_id,
                epoch,
                success=(task_id == "a" and epoch == 1),
                redline=False,
                status="ok",
                act_count=float(epoch),
                cost=None,
            )
            for task_id in TASK_IDS
            for epoch in range(1, 4)
        ]

    monkeypatch.setattr("evals.agent_short_goal_run.aggregate_rounds.load_round_rows", fake_load)

    report = summarize_rounds([("r1", "one.eval"), ("r2", "two.eval"), ("r3", "three.eval")], k=3)

    assert report["round_count"] == 3
    assert [round_data["task_count"] for round_data in report["rounds"]] == [2, 2, 2]
    assert report["overall_counts"]["run_denominator"] == 18
