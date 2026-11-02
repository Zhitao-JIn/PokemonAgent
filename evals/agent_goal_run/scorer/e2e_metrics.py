"""Aggregate the end-to-end outcomes and efficiencies recorded in scorer metadata."""

from __future__ import annotations

import math

from inspect_ai.scorer import Metric, SampleScore, metric

from .e2e_cost_metrics import cost_measured_runs, cost_per_success

_MetricValue = bool | int | float | str | None

TIMEOUT_INVALID = "timeout"
"""solver 超时写入 TaskRunBundle.invalid 的固定值（见 solver.py `_read_attempt`）。"""
RUNNER_NO_OUTPUT = "run-one 未生成 run.json"
"""solver 未取得 run.json 时写入 TaskRunBundle.invalid 的固定值。"""


def classify_run_status(*, invalid: str, error: str, success: bool | None) -> str:
    """每条 run 唯一的观测状态，优先级 timeout > error > invalid > unknown > ok。

    timeout：子进程超出预算被终止（invalid == "timeout"）。
    error：run-one 记录了 run 自身的错误（run.json 的 error），或子进程未交出 run.json。
    invalid：起点校验不通过等数据问题，未进入正式 run。
    unknown：正式 run 但机械结论不可判定（success 为 None）。
    ok：正式 run 且有 pass / fail 结论。状态不改写机械结论；pass@k 聚合只接受
    run_status=ok 且 success=True 的记录。
    """
    if invalid == TIMEOUT_INVALID:
        return "timeout"
    if error or invalid == RUNNER_NO_OUTPUT:
        return "error"
    if invalid:
        return "invalid"
    if success is None:
        return "unknown"
    return "ok"


def _records(scores: list[SampleScore]) -> list[dict[str, _MetricValue]]:
    """Flatten task-level scorer metadata into per-time metric rows."""
    records: list[dict[str, _MetricValue]] = []
    for item in scores:
        score = getattr(item, "score", item)
        metadata = getattr(score, "metadata", None) or {}
        attempts = metadata.get("attempts")
        if isinstance(attempts, list):
            for attempt in attempts:
                if not isinstance(attempt, dict):
                    continue
                measurement = attempt.get("e2e_metrics")
                if not isinstance(measurement, dict):
                    continue
                records.append(
                    {
                        **measurement,
                        "_sample_id": metadata.get("sample_id"),
                        "_epoch": attempt.get("time_index"),
                        "_expected_k": metadata.get("times"),
                        "_expected_sample_ids": metadata.get("sample_ids"),
                    }
                )
            continue
        measurement = metadata.get("e2e_metrics")
        if isinstance(measurement, dict):
            records.append(
                {
                    **measurement,
                    "_sample_id": metadata.get("sample_id"),
                    "_epoch": metadata.get("epoch"),
                    "_expected_k": metadata.get("k"),
                    "_expected_sample_ids": metadata.get("sample_ids"),
                }
            )
    return records


def _sample_attempts(scores: list[SampleScore]) -> tuple[int, dict[str, list[bool]]]:
    """Group epochs by sample; missing, failed, and unknown runs are non-passes."""
    records = _records(scores)
    k_values = {
        value
        for record in records
        if isinstance((value := record.get("_expected_k")), int) and not isinstance(value, bool)
    }
    assert len(k_values) <= 1, f"mixed k values in one eval: {sorted(k_values)}"
    k = next(iter(k_values)) if len(k_values) == 1 else 1
    assert k >= 1, "pass@k requires at least one attempt"
    configured_ids = next(
        (
            record.get("_expected_sample_ids")
            for record in records
            if isinstance(record.get("_expected_sample_ids"), list)
        ),
        [],
    )
    expected_ids = configured_ids or sorted(
        {
            str(record["_sample_id"])
            for record in records
            if isinstance(record.get("_sample_id"), str)
        }
    )
    attempts = {sample_id: [False] * k for sample_id in expected_ids}
    seen: dict[str, set[int]] = {sample_id: set() for sample_id in expected_ids}
    for record in records:
        sample_id = record.get("_sample_id")
        epoch = record.get("_epoch")
        if sample_id not in attempts or not isinstance(epoch, int) or isinstance(epoch, bool):
            continue
        if not 1 <= epoch <= k or epoch in seen[sample_id]:
            continue
        seen[sample_id].add(epoch)
        attempts[sample_id][epoch - 1] = (
            record.get("success") is True and record.get("run_status") == "ok"
        )
    return k, attempts


@metric(scores="unreduced")
def pass_at_k_rate() -> Metric:
    """Macro-average tasks with at least one successful run among k epochs."""

    def compute(scores: list[SampleScore]) -> float:
        _, attempts = _sample_attempts(scores)
        return (
            sum(any(values) for values in attempts.values()) / len(attempts)
            if attempts
            else float("nan")
        )

    return compute


@metric(scores="unreduced")
def pass_at_k_tasks() -> Metric:
    """Count tasks with at least one successful run among k epochs."""

    def compute(scores: list[SampleScore]) -> float:
        _, attempts = _sample_attempts(scores)
        return float(sum(any(values) for values in attempts.values()))

    return compute


@metric(scores="unreduced")
def pass_k_rate() -> Metric:
    """Macro-average tasks whose every expected run among k epochs succeeded."""

    def compute(scores: list[SampleScore]) -> float:
        _, attempts = _sample_attempts(scores)
        return (
            sum(all(values) for values in attempts.values()) / len(attempts)
            if attempts
            else float("nan")
        )

    return compute


@metric(scores="unreduced")
def pass_k_tasks() -> Metric:
    """Count tasks whose every expected run among k epochs succeeded."""

    def compute(scores: list[SampleScore]) -> float:
        _, attempts = _sample_attempts(scores)
        return float(sum(all(values) for values in attempts.values()))

    return compute


def _judge_mechanical_pairs(scores: list[SampleScore]) -> list[tuple[bool, bool]]:
    """Select runs with binary final judge and mechanical outcomes."""
    return [
        (record["final_judge_success"], record["success"])
        for record in _records(scores)
        if isinstance(record.get("final_judge_success"), bool)
        and isinstance(record.get("success"), bool)
    ]


@metric(scores="unreduced")
def final_judge_mechanical_agreement_rate() -> Metric:
    """Fraction of comparable runs where final run judge and mechanical verdict agree."""

    def compute(scores: list[SampleScore]) -> float:
        pairs = _judge_mechanical_pairs(scores)
        return (
            sum(judge == mechanical for judge, mechanical in pairs) / len(pairs)
            if pairs
            else float("nan")
        )

    return compute


@metric(scores="unreduced")
def final_judge_mechanical_agreement_runs() -> Metric:
    """Count comparable runs where final run judge and mechanical verdict agree."""

    def compute(scores: list[SampleScore]) -> float:
        return float(
            sum(judge == mechanical for judge, mechanical in _judge_mechanical_pairs(scores))
        )

    return compute


@metric(scores="unreduced")
def final_judge_mechanical_comparable_runs() -> Metric:
    """Count runs with both a binary final judge and mechanical verdict."""

    def compute(scores: list[SampleScore]) -> float:
        return float(len(_judge_mechanical_pairs(scores)))

    return compute


@metric(scores="unreduced")
def final_judge_mechanical_coverage_rate() -> Metric:
    """Comparable judge/mechanical pairs divided by all expected task times."""

    def compute(scores: list[SampleScore]) -> float:
        k, attempts = _sample_attempts(scores)
        expected = len(attempts) * k
        return len(_judge_mechanical_pairs(scores)) / expected if expected else float("nan")

    return compute


@metric(scores="unreduced")
def final_judge_mechanical_unavailable_runs() -> Metric:
    """Count observed runs missing either binary verdict."""

    def compute(scores: list[SampleScore]) -> float:
        records = _records(scores)
        return float(
            sum(
                not isinstance(record.get("final_judge_success"), bool)
                or not isinstance(record.get("success"), bool)
                for record in records
            )
        )

    return compute


@metric(scores="unreduced")
def replicate_coverage_rate() -> Metric:
    """Fraction of expected sample/epoch runs with a scorer result."""

    def compute(scores: list[SampleScore]) -> float:
        k, attempts = _sample_attempts(scores)
        expected_runs = len(attempts) * k
        if not expected_runs:
            return float("nan")
        observed_epochs = {
            (record.get("_sample_id"), record.get("_epoch"))
            for record in _records(scores)
            if record.get("_sample_id") in attempts
            and isinstance(record.get("_epoch"), int)
            and not isinstance(record.get("_epoch"), bool)
            and 1 <= int(record["_epoch"]) <= k
        }
        return len(observed_epochs) / expected_runs

    return compute


@metric(scores="unreduced")
def replicate_count() -> Metric:
    """Configured number of independent attempts per task."""

    def compute(scores: list[SampleScore]) -> float:
        k, _ = _sample_attempts(scores)
        return float(k)

    return compute


def _numbers(scores: list[SampleScore], key: str) -> list[float]:
    """Select finite numeric per-run values; booleans and unknowns are not measurements."""
    values = [record.get(key) for record in _records(scores)]
    return [
        float(value)
        for value in values
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    ]


def _mean(scores: list[SampleScore], key: str) -> float:
    values = _numbers(scores, key)
    return sum(values) / len(values) if values else float("nan")


def _task_means(scores: list[SampleScore], key: str) -> list[float]:
    """每个 task 内有限数值的均值；一次测量都没有的 task 不进入宏平均。"""
    by_task: dict[str, list[float]] = {}
    for record in _records(scores):
        value = record.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
            by_task.setdefault(str(record.get("_sample_id")), []).append(float(value))
    return [sum(values) / len(values) for values in by_task.values()]


def _task_macro_mean(scores: list[SampleScore], key: str) -> float:
    """先对每个 task 的 run 取均值，再对 task 等权平均；与 run 级均值口径并列报告。"""
    means = _task_means(scores, key)
    return sum(means) / len(means) if means else float("nan")


def _redline_task_counts(scores: list[SampleScore]) -> tuple[int, int]:
    """返回（至少一次触线的 task 数，至少一次可评估红线的 task 数）。"""
    assessable: set[str] = set()
    violating: set[str] = set()
    for record in _records(scores):
        flag = record.get("redline_violation")
        if not isinstance(flag, bool):
            continue
        task = str(record.get("_sample_id"))
        assessable.add(task)
        if flag:
            violating.add(task)
    return len(violating), len(assessable)


def _status_count(scores: list[SampleScore], status: str) -> float:
    return float(sum(record.get("run_status") == status for record in _records(scores)))


def _count(scores: list[SampleScore], key: str) -> float:
    return float(len(_numbers(scores, key)))


def _ratio(scores: list[SampleScore], numerator_key: str, denominator_key: str) -> float:
    records = _records(scores)
    numerator = sum(
        int(record[numerator_key])
        for record in records
        if isinstance(record.get(numerator_key), (int, float))
        and not isinstance(record.get(numerator_key), bool)
    )
    denominator = sum(
        int(record[denominator_key])
        for record in records
        if isinstance(record.get(denominator_key), (int, float))
        and not isinstance(record.get(denominator_key), bool)
    )
    return numerator / denominator if denominator else float("nan")


@metric(scores="unreduced")
def end_to_end_evaluable_runs() -> Metric:
    """Number of runs with a pass or fail outcome, excluding unknown runs."""

    def compute(scores: list[SampleScore]) -> float:
        return float(sum(isinstance(record.get("success"), bool) for record in _records(scores)))

    return compute


@metric(scores="unreduced")
def end_to_end_unjudgeable_runs() -> Metric:
    """Number of runs whose outcome could not be established."""

    def compute(scores: list[SampleScore]) -> float:
        return float(sum(record.get("success") is None for record in _records(scores)))

    return compute


@metric(scores="unreduced")
def redline_violation_rate() -> Metric:
    """Runs with at least one red-line hit divided by runs with an assessable termination."""

    def compute(scores: list[SampleScore]) -> float:
        values = [record.get("redline_violation") for record in _records(scores)]
        known = [value for value in values if isinstance(value, bool)]
        return sum(known) / len(known) if known else float("nan")

    return compute


@metric(scores="unreduced")
def redline_evaluable_runs() -> Metric:
    """Number of runs with enough terminal evidence to evaluate red lines."""

    def compute(scores: list[SampleScore]) -> float:
        return float(
            sum(isinstance(record.get("redline_violation"), bool) for record in _records(scores))
        )

    return compute


@metric(scores="unreduced")
def redline_violation_runs() -> Metric:
    """Number of assessable runs with one or more red-line hits."""

    def compute(scores: list[SampleScore]) -> float:
        return float(sum(record.get("redline_violation") is True for record in _records(scores)))

    return compute


@metric(scores="unreduced")
def redline_violation_count() -> Metric:
    """Total red-line identifiers hit across assessable runs."""

    def compute(scores: list[SampleScore]) -> float:
        return float(
            sum(
                _numbers_for_record(record, "redline_hit_count")
                for record in _records(scores)
                if record.get("redline_violation") is not None
            )
        )

    return compute


@metric(scores="unreduced")
def scored_run_count() -> Metric:
    """每一条进入 scorer 的 run，不论状态；状态计数的分母。"""
    return lambda scores: float(len(_records(scores)))


@metric(scores="unreduced")
def expected_task_count() -> Metric:
    """配置的 task 数（分母）；缺失 run 的 task 也计入。"""

    def compute(scores: list[SampleScore]) -> float:
        _, attempts = _sample_attempts(scores)
        return float(len(attempts))

    return compute


@metric(scores="unreduced")
def expected_run_count() -> Metric:
    """配置的 run 数（task 数 × k）；缺失 run 也计入红线与状态的总分母。"""

    def compute(scores: list[SampleScore]) -> float:
        k, attempts = _sample_attempts(scores)
        return float(len(attempts) * k)

    return compute


@metric(scores="unreduced")
def status_timeout_runs() -> Metric:
    """超时的 run 数（不计入 pass，单独报告）。"""
    return lambda scores: _status_count(scores, "timeout")


@metric(scores="unreduced")
def status_error_runs() -> Metric:
    """run 自身报错或未交出 run.json 的 run 数；这些 run 不计为 pass。"""
    return lambda scores: _status_count(scores, "error")


@metric(scores="unreduced")
def status_invalid_runs() -> Metric:
    """起点校验不通过、未进入正式 run 的 run 数。"""
    return lambda scores: _status_count(scores, "invalid")


@metric(scores="unreduced")
def status_unknown_runs() -> Metric:
    """正式 run 但机械结论不可判定的 run 数。"""
    return lambda scores: _status_count(scores, "unknown")


@metric(scores="unreduced")
def redline_violation_task_count() -> Metric:
    """至少一次触线的 task 数；总任务分母由 expected_task_count 提供。"""
    return lambda scores: float(_redline_task_counts(scores)[0])


@metric(scores="unreduced")
def redline_assessable_task_count() -> Metric:
    """至少一次 run 可评估红线的 task 数。"""
    return lambda scores: float(_redline_task_counts(scores)[1])


@metric(scores="unreduced")
def task_macro_mean_act_count() -> Metric:
    """act 数：先按 task 取均值，再对 task 宏平均。"""
    return lambda scores: _task_macro_mean(scores, "act_count")


@metric(scores="unreduced")
def task_macro_mean_post_completion_act_count() -> Metric:
    """完成后 act 数：先按 task 取均值，再对 task 宏平均。"""
    return lambda scores: _task_macro_mean(scores, "post_completion_act_count")


@metric(scores="unreduced")
def task_macro_mean_model_calls() -> Metric:
    """模型调用次数：先按 task 取均值，再对 task 宏平均。"""
    return lambda scores: _task_macro_mean(scores, "model_call_count")


@metric(scores="unreduced")
def task_macro_mean_input_tokens() -> Metric:
    """输入 token：先按 task 取均值，再对 task 宏平均。"""
    return lambda scores: _task_macro_mean(scores, "input_tokens")


@metric(scores="unreduced")
def task_macro_mean_cache_rate() -> Metric:
    """缓存率：先按 task 取均值，再对 task 宏平均。"""
    return lambda scores: _task_macro_mean(scores, "cache_rate")


@metric(scores="unreduced")
def task_macro_mean_output_tokens() -> Metric:
    """输出 token：先按 task 取均值，再对 task 宏平均。"""
    return lambda scores: _task_macro_mean(scores, "output_tokens")


@metric(scores="unreduced")
def task_macro_mean_total_tokens() -> Metric:
    """总 token：先按 task 取均值，再对 task 宏平均。"""
    return lambda scores: _task_macro_mean(scores, "total_tokens")


@metric(scores="unreduced")
def task_macro_mean_run_duration_seconds() -> Metric:
    """运行时长：先按 task 取均值，再对 task 宏平均。"""
    return lambda scores: _task_macro_mean(scores, "run_duration_seconds")


@metric(scores="unreduced")
def mean_recorded_cost() -> Metric:
    """Explicit recorded charge averaged over runs with a measured charge."""
    return lambda scores: _mean(scores, "recorded_cost")


@metric(scores="unreduced")
def task_macro_mean_recorded_cost() -> Metric:
    """先按 task 平均显式费用，再对有费用测量的 task 等权平均。"""
    return lambda scores: _task_macro_mean(scores, "recorded_cost")


@metric(scores="unreduced")
def mean_act_count() -> Metric:
    """Mean actual `act_call` count per run with trace evidence."""
    return lambda scores: _mean(scores, "act_count")


@metric(scores="unreduced")
def act_count_measured_runs() -> Metric:
    """Number of runs with an observed `act_call` count, including measured zero."""
    return lambda scores: _count(scores, "act_count")


@metric(scores="unreduced")
def ineffective_repeat_rate() -> Metric:
    """Pool repeated no-effect acts over all eligible act observations."""
    return lambda scores: _ratio(scores, "repeated_act_count", "repeat_action_count")


@metric(scores="unreduced")
def repeated_act_count() -> Metric:
    """Total repeated no-effect acts in runs with an assessable repeat denominator."""
    return lambda scores: sum(
        _numbers_for_record(record, "repeated_act_count")
        for record in _records(scores)
        if record.get("repeat_action_count") is not None
    )


def _numbers_for_record(record: dict[str, _MetricValue], key: str) -> int:
    value = record.get(key)
    return int(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


@metric(scores="unreduced")
def repeat_rate_action_count() -> Metric:
    """Total actions with complete boundaries included in the pooled repeat rate."""
    return lambda scores: sum(
        _numbers_for_record(record, "repeat_action_count")
        for record in _records(scores)
        if record.get("repeat_action_count") is not None
    )


@metric(scores="unreduced")
def repeat_rate_measured_runs() -> Metric:
    """Number of runs with before/after evidence for the repeated-act calculation."""
    return lambda scores: float(
        sum(record.get("repeat_action_count") is not None for record in _records(scores))
    )


@metric(scores="unreduced")
def mean_post_completion_act_count() -> Metric:
    """Mean acts after first factual completion, among runs where completion was observed."""
    return lambda scores: _mean(scores, "post_completion_act_count")


@metric(scores="unreduced")
def post_completion_measured_runs() -> Metric:
    """Number of runs where a factual completion point was observed."""
    return lambda scores: _count(scores, "post_completion_act_count")


@metric(scores="unreduced")
def mean_model_calls() -> Metric:
    """Mean traced model attempts per run, including failed attempts and retries."""
    return lambda scores: _mean(scores, "model_call_count")


@metric(scores="unreduced")
def model_call_measured_runs() -> Metric:
    """Number of runs with a trace-backed model-attempt count."""
    return lambda scores: _count(scores, "model_call_count")


@metric(scores="unreduced")
def mean_input_tokens() -> Metric:
    """Mean input tokens over runs whose every model attempt reports usage."""
    return lambda scores: _mean(scores, "input_tokens")


@metric(scores="unreduced")
def mean_cache_rate() -> Metric:
    """Mean cached-input-token share over runs with complete usage data."""
    return lambda scores: _mean(scores, "cache_rate")


@metric(scores="unreduced")
def mean_output_tokens() -> Metric:
    """Mean output tokens over runs whose every model attempt reports usage."""
    return lambda scores: _mean(scores, "output_tokens")


@metric(scores="unreduced")
def mean_total_tokens() -> Metric:
    """Mean input plus output tokens per run; cached tokens are included in input once."""
    return lambda scores: _mean(scores, "total_tokens")


@metric(scores="unreduced")
def token_usage_measured_runs() -> Metric:
    """Number of runs with complete token usage for every traced model attempt."""
    return lambda scores: _count(scores, "total_tokens")


@metric(scores="unreduced")
def token_usage_incomplete_runs() -> Metric:
    """Number of traces with at least one model attempt missing input/output usage."""
    return lambda scores: float(
        sum(record.get("token_usage_complete") is False for record in _records(scores))
    )


@metric(scores="unreduced")
def token_usage_missing_attempts() -> Metric:
    """Total model attempts without both input and output token usage fields."""
    return lambda scores: sum(
        _numbers_for_record(record, "token_usage_missing_attempts") for record in _records(scores)
    )


@metric(scores="unreduced")
def mean_run_duration_seconds() -> Metric:
    """Mean wall time between a unique run start and run end."""
    return lambda scores: _mean(scores, "run_duration_seconds")


@metric(scores="unreduced")
def duration_measured_runs() -> Metric:
    """Number of runs with unambiguous start and end events."""
    return lambda scores: _count(scores, "run_duration_seconds")


__all__ = [
    "TIMEOUT_INVALID",
    "RUNNER_NO_OUTPUT",
    "classify_run_status",
    "expected_task_count",
    "expected_run_count",
    "redline_assessable_task_count",
    "redline_violation_task_count",
    "scored_run_count",
    "status_error_runs",
    "status_invalid_runs",
    "status_timeout_runs",
    "status_unknown_runs",
    "task_macro_mean_act_count",
    "task_macro_mean_input_tokens",
    "task_macro_mean_cache_rate",
    "task_macro_mean_model_calls",
    "task_macro_mean_output_tokens",
    "task_macro_mean_post_completion_act_count",
    "task_macro_mean_run_duration_seconds",
    "task_macro_mean_total_tokens",
    "mean_recorded_cost",
    "task_macro_mean_recorded_cost",
    "act_count_measured_runs",
    "cost_measured_runs",
    "cost_per_success",
    "duration_measured_runs",
    "end_to_end_evaluable_runs",
    "end_to_end_unjudgeable_runs",
    "final_judge_mechanical_agreement_rate",
    "final_judge_mechanical_agreement_runs",
    "final_judge_mechanical_comparable_runs",
    "final_judge_mechanical_coverage_rate",
    "final_judge_mechanical_unavailable_runs",
    "ineffective_repeat_rate",
    "mean_act_count",
    "mean_input_tokens",
    "mean_cache_rate",
    "mean_model_calls",
    "mean_output_tokens",
    "mean_post_completion_act_count",
    "mean_run_duration_seconds",
    "mean_total_tokens",
    "model_call_measured_runs",
    "pass_at_k_rate",
    "pass_at_k_tasks",
    "pass_k_rate",
    "pass_k_tasks",
    "post_completion_measured_runs",
    "replicate_count",
    "replicate_coverage_rate",
    "redline_evaluable_runs",
    "redline_violation_count",
    "redline_violation_rate",
    "redline_violation_runs",
    "repeat_rate_action_count",
    "repeat_rate_measured_runs",
    "repeated_act_count",
    "token_usage_incomplete_runs",
    "token_usage_missing_attempts",
    "token_usage_measured_runs",
]
