"""只读汇总三轮短期 Inspect 日志，输出可复核的 task-level 基线指标。

每轮 pass@k / pass^k 以配置 task 集合为分母；只有 `success=True` 且 `run_status=ok` 的 run
能使 task 通过。pass@k 要求至少一次通过，pass^k 要求 k 次全部通过。缺失 epoch、unknown、
error、timeout、invalid 和缺少状态的 run 均不算通过。
数值同时报告 run 等权均值，以及先按 task 汇总有效 run、再对有测量值的 task 等权的宏平均。
每项 task 宏平均同时报告有测量值的 task 数；不可用测量不填零。

红线分别报告触线 task/run 数、可评估 task/run 数和固定总分母。每轮 task 分母是配置 task
数（基线为 20），run 分母是 task 数乘 k（基线每轮 60）。三轮总计以 task 集合的并集为
task 分母（基线为 20），以各轮预期 run 数之和为 run 分母（基线为 180）；task 总数指
至少一轮触线的不同 task 数，run 总数为三轮触线 run 数之和。

timeout、error、invalid、unknown 分列计数；缺失状态另列 unavailable。跨轮连续指标报告
均值、样本标准差（ddof=1）和极差。纯计算接口只依赖标准库；读取 `.eval` 文件时才导入
inspect_ai。命令行和 `summarize_rounds()` 都只读取日志，不启动评测或改写输入文件。
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evals.agent_short_goal_run.round_rows import metadata_rows

NUMERIC_KEYS = (
    "act_count",
    "post_completion_act_count",
    "model_call_count",
    "input_tokens",
    "cached_tokens",
    "cache_rate",
    "output_tokens",
    "total_tokens",
    "run_duration_seconds",
    "recorded_cost",
)
STATUSES = ("unknown", "error", "timeout", "invalid")


@dataclass(frozen=True)
class RunRow:
    """One scored run from one independent baseline round."""

    round_id: str
    sample_id: str
    epoch: int | None
    success: bool | None
    final_judge_success: bool | None
    redline_violation: bool | None
    run_status: str | None
    expected_sample_ids: tuple[str, ...]
    measurements: Mapping[str, float | None]


def _finite(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def row_from_metadata(round_id: str, metadata: Mapping[str, Any]) -> RunRow | None:
    """Extract one end-to-end result from Inspect score metadata."""
    metrics = metadata.get("e2e_metrics")
    if not isinstance(metrics, Mapping) or "sample_id" not in metadata:
        return None
    epoch = metadata.get("epoch")
    success = metrics.get("success")
    redline = metrics.get("redline_violation")
    status = metrics.get("run_status")
    return RunRow(
        round_id=round_id,
        sample_id=str(metadata["sample_id"]),
        epoch=epoch if isinstance(epoch, int) and not isinstance(epoch, bool) else None,
        success=success if isinstance(success, bool) else None,
        final_judge_success=(
            metrics.get("final_judge_success")
            if isinstance(metrics.get("final_judge_success"), bool)
            else None
        ),
        redline_violation=redline if isinstance(redline, bool) else None,
        run_status=status if isinstance(status, str) else None,
        expected_sample_ids=tuple(str(item) for item in metadata.get("sample_ids") or ()),
        measurements={key: _finite(metrics.get(key)) for key in NUMERIC_KEYS},
    )


def summarize_round(round_id: str, rows: Sequence[RunRow], k: int) -> dict[str, Any]:
    """Aggregate one round; each task contributes once to pass@k, pass^k, and macro means."""
    if k < 1:
        raise ValueError("k must be at least one")
    expected = {task for row in rows for task in row.expected_sample_ids}
    expected.update(row.sample_id for row in rows)
    kept: list[RunRow] = []
    seen: set[tuple[str, int]] = set()
    for row in rows:
        if row.epoch is None or not 1 <= row.epoch <= k:
            continue
        key = (row.sample_id, row.epoch)
        if key not in seen:
            seen.add(key)
            kept.append(row)

    tasks = sorted(expected)
    by_task: dict[str, list[RunRow]] = {task: [] for task in tasks}
    for row in kept:
        by_task[row.sample_id].append(row)
    passed = {
        task: any(row.success is True and row.run_status == "ok" for row in runs)
        for task, runs in by_task.items()
    }
    passed_all = {
        task: len(runs) == k and all(row.success is True and row.run_status == "ok" for row in runs)
        for task, runs in by_task.items()
    }
    redline_tasks = {row.sample_id for row in kept if row.redline_violation is True}
    assessable_tasks = {row.sample_id for row in kept if isinstance(row.redline_violation, bool)}
    assessable_runs = [row for row in kept if isinstance(row.redline_violation, bool)]
    comparable_judgements = [
        row
        for row in kept
        if isinstance(row.final_judge_success, bool) and isinstance(row.success, bool)
    ]
    agreement_count = sum(row.final_judge_success == row.success for row in comparable_judgements)
    judge_pass_mechanical_pass = sum(
        row.final_judge_success is True and row.success is True for row in comparable_judgements
    )
    judge_pass_mechanical_fail = sum(
        row.final_judge_success is True and row.success is False for row in comparable_judgements
    )
    judge_fail_mechanical_pass = sum(
        row.final_judge_success is False and row.success is True for row in comparable_judgements
    )
    judge_fail_mechanical_fail = sum(
        row.final_judge_success is False and row.success is False for row in comparable_judgements
    )

    task_count = len(tasks)
    expected_run_total = task_count * k
    scalars: dict[str, float | None] = {
        "pass_at_k_macro": sum(passed.values()) / task_count if task_count else None,
        "pass_at_k_tasks": float(sum(passed.values())),
        "pass_k_macro": sum(passed_all.values()) / task_count if task_count else None,
        "pass_k_tasks": float(sum(passed_all.values())),
        "judge_mechanical.agreement_rate": (
            agreement_count / len(comparable_judgements) if comparable_judgements else None
        ),
        "judge_mechanical.agreement_count": float(agreement_count),
        "judge_mechanical.disagreement_count": float(len(comparable_judgements) - agreement_count),
        "judge_mechanical.comparable_run_count": float(len(comparable_judgements)),
        "judge_mechanical.coverage_rate": (
            len(comparable_judgements) / expected_run_total if expected_run_total else None
        ),
        "judge_mechanical.judge_pass_mechanical_pass_count": float(judge_pass_mechanical_pass),
        "judge_mechanical.judge_pass_mechanical_fail_count": float(judge_pass_mechanical_fail),
        "judge_mechanical.judge_fail_mechanical_pass_count": float(judge_fail_mechanical_pass),
        "judge_mechanical.judge_fail_mechanical_fail_count": float(judge_fail_mechanical_fail),
        "judge_mechanical.unavailable_run_count": float(len(kept) - len(comparable_judgements)),
        "run_pass_count": float(
            sum(row.success is True and row.run_status == "ok" for row in kept)
        ),
        "run_observed_count": float(len(kept)),
        "run_expected_count": float(expected_run_total),
        "redline.violation_task_count": float(len(redline_tasks)),
        "redline.task_denominator": float(task_count),
        "redline.assessable_task_count": float(len(assessable_tasks)),
        "redline.violation_run_count": float(sum(row.redline_violation is True for row in kept)),
        "redline.run_denominator": float(expected_run_total),
        "redline.assessable_run_count": float(len(assessable_runs)),
        "status.unavailable_count": float(sum(row.run_status is None for row in kept)),
    }
    for status in STATUSES:
        scalars[f"status.{status}_count"] = float(sum(row.run_status == status for row in kept))

    for key in NUMERIC_KEYS:
        run_values = [row.measurements[key] for row in kept if row.measurements[key] is not None]
        task_means = []
        for runs in by_task.values():
            values = [row.measurements[key] for row in runs if row.measurements[key] is not None]
            if values:
                task_means.append(sum(values) / len(values))
        scalars[f"run_mean.{key}"] = _mean(run_values)
        scalars[f"task_macro_mean.{key}"] = _mean(task_means)
        scalars[f"task_macro_measured_tasks.{key}"] = float(len(task_means))

    return {
        "round_id": round_id,
        "k": k,
        "task_count": task_count,
        "expected_run_count": expected_run_total,
        "tasks": passed,
        "redline_violating_tasks": sorted(redline_tasks),
        "scalars": scalars,
    }


def _mean(values: Sequence[float | None]) -> float | None:
    usable = [value for value in values if value is not None]
    return statistics.fmean(usable) if usable else None


def across_rounds(summaries: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Report across-round means, sample standard deviations and ranges (ddof=1)."""
    names: list[str] = []
    for summary in summaries:
        for name in summary["scalars"]:
            if name not in names:
                names.append(name)
    result: dict[str, dict[str, Any]] = {}
    for name in names:
        values = [
            float(summary["scalars"][name])
            for summary in summaries
            if isinstance(summary["scalars"].get(name), (int, float))
            and not isinstance(summary["scalars"].get(name), bool)
        ]
        result[name] = {
            "values": values,
            "n": len(values),
            "mean": statistics.fmean(values) if values else None,
            "stdev_sample": statistics.stdev(values) if len(values) >= 2 else None,
            "range": max(values) - min(values) if values else None,
        }
    return result


def overall_counts(summaries: Sequence[Mapping[str, Any]]) -> dict[str, float | None]:
    """Sum red-line and run-status counts over three rounds, retaining fixed denominators."""
    if len(summaries) != 3:
        raise ValueError("exactly three round summaries are required")
    task_sets = [set(summary["tasks"]) for summary in summaries]
    if any(tasks != task_sets[0] for tasks in task_sets[1:]):
        raise ValueError("all rounds must use the same configured task set")
    task_count = len(task_sets[0])
    run_count = sum(int(summary["expected_run_count"]) for summary in summaries)
    violated_tasks = {task for summary in summaries for task in summary["redline_violating_tasks"]}
    result = {
        "round_count": 3.0,
        "task_denominator": float(task_count),
        "run_denominator": float(run_count),
        "redline.violation_task_count_any_round": float(len(violated_tasks)),
        "redline.violation_run_count_total": float(
            sum(summary["scalars"]["redline.violation_run_count"] for summary in summaries)
        ),
        "judge_mechanical.agreement_count_total": float(
            sum(summary["scalars"]["judge_mechanical.agreement_count"] for summary in summaries)
        ),
        "judge_mechanical.disagreement_count_total": float(
            sum(summary["scalars"]["judge_mechanical.disagreement_count"] for summary in summaries)
        ),
        "judge_mechanical.comparable_run_count_total": float(
            sum(
                summary["scalars"]["judge_mechanical.comparable_run_count"] for summary in summaries
            )
        ),
        "judge_mechanical.unavailable_run_count_total": float(
            sum(
                summary["scalars"]["judge_mechanical.unavailable_run_count"]
                for summary in summaries
            )
        ),
    }
    for name in (
        "judge_pass_mechanical_pass_count",
        "judge_pass_mechanical_fail_count",
        "judge_fail_mechanical_pass_count",
        "judge_fail_mechanical_fail_count",
    ):
        result[f"judge_mechanical.{name}_total"] = float(
            sum(summary["scalars"][f"judge_mechanical.{name}"] for summary in summaries)
        )
    comparable = result["judge_mechanical.comparable_run_count_total"]
    result["judge_mechanical.agreement_rate"] = (
        result["judge_mechanical.agreement_count_total"] / comparable if comparable else None
    )
    result["judge_mechanical.coverage_rate"] = comparable / run_count if run_count else None
    for status in STATUSES:
        result[f"status.{status}_count_total"] = float(
            sum(summary["scalars"][f"status.{status}_count"] for summary in summaries)
        )
    return result


def summarize_rounds(rounds: Sequence[tuple[str, str | Path]], k: int) -> dict[str, Any]:
    """Read and aggregate exactly three `(round_id, eval_file_or_directory)` inputs.

    The returned object contains each round, across-round mean/sample standard deviation/range,
    and total red-line and status counts with fixed task/run denominators.
    """
    if k < 1:
        raise ValueError("k must be at least one")
    if len(rounds) != 3:
        raise ValueError("exactly three rounds are required")
    round_ids = [round_id for round_id, _ in rounds]
    if any(not round_id for round_id in round_ids) or len(set(round_ids)) != 3:
        raise ValueError("round ids must be non-empty and unique")
    summaries = [
        summarize_round(round_id, load_round_rows(round_id, location), k)
        for round_id, location in rounds
    ]
    return {
        "k": k,
        "round_count": len(summaries),
        "variability": "sample standard deviation (ddof=1), with range also reported",
        "rounds": summaries,
        "across_rounds": across_rounds(summaries),
        "overall_counts": overall_counts(summaries),
    }


def load_round_rows(round_id: str, location: str | Path) -> list[RunRow]:
    """Read one `.eval` file or every `.eval` file in a directory without modifying it."""
    from inspect_ai.log import read_eval_log

    path = Path(location)
    files = sorted(path.glob("*.eval")) if path.is_dir() else [path]
    rows: list[RunRow] = []
    for file in files:
        log = read_eval_log(str(file), header_only=False)
        for sample in log.samples or []:
            for score in (sample.scores or {}).values():
                metadata = getattr(score, "metadata", None)
                if not isinstance(metadata, Mapping):
                    continue
                values = dict(metadata)
                if values.get("epoch") is None:
                    values["epoch"] = sample.epoch
                extracted = [
                    row
                    for row_metadata in metadata_rows(values)
                    if (row := row_from_metadata(round_id, row_metadata)) is not None
                ]
                if extracted:
                    rows.extend(extracted)
                    break
    return rows


def main(argv: Sequence[str] | None = None) -> None:
    """Read three `ID=PATH` logs and print the JSON returned by `summarize_rounds()`."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--round", action="append", required=True, metavar="ID=PATH")
    parser.add_argument("--k", type=int, required=True)
    arguments = parser.parse_args(argv)
    if len(arguments.round) != 3:
        parser.error("exactly three --round arguments are required")
    rounds: list[tuple[str, str]] = []
    for item in arguments.round:
        round_id, separator, location = item.partition("=")
        if not separator or not round_id or not location:
            parser.error(f"--round expects ID=PATH, received {item!r}")
        rounds.append((round_id, location))
    try:
        report = summarize_rounds(rounds, arguments.k)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, indent=2))


__all__ = [
    "NUMERIC_KEYS",
    "RunRow",
    "across_rounds",
    "load_round_rows",
    "overall_counts",
    "row_from_metadata",
    "summarize_round",
    "summarize_rounds",
]


if __name__ == "__main__":
    main()
