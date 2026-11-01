"""Legacy judged accuracy helpers; short E2E pass@k aggregation lives in `e2e_metrics`."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence

from .score import Score

Metric = Callable[[Sequence[Score]], "float | None"]
"""一个指标：一组 Score 聚成一个数；没有可入算的样本时 None（报告里写 n/a）。"""


def _judged(scores: Sequence[Score]) -> list[tuple[str, float]]:
    """可判定的 verdict 型 (sample_id, 1.0/0.0)，其余（graded / unjudgeable）不进指标。"""
    return [
        (s.sample_id, s.value)
        for s in scores
        if s.kind == "verdict" and s.outcome in ("pass", "fail")
    ]


def accuracy(scores: Sequence[Score]) -> float | None:
    """成功率：可判定样本里 pass 的比例。"""
    judged = _judged(scores)
    if not judged:
        return None
    return sum(v for _, v in judged) / len(judged)


def stderr(scores: Sequence[Score]) -> float | None:
    """成功率的标准误 √(p(1−p)/n)；可判定样本 <2 时 None（单样本谈误差无意义）。"""
    judged = _judged(scores)
    if len(judged) < 2:
        return None
    p = sum(v for _, v in judged) / len(judged)
    return math.sqrt(p * (1 - p) / len(judged))


__all__ = ["Metric", "accuracy", "stderr"]
