"""按评测档位推导单样本运行预算。"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from evals.agent_goal_run.dataset.schemas import EvalSample


def derive_sample_budget(sample: EvalSample, config: Mapping[str, Any]) -> dict[str, int]:
    """读取档位配置的时限；长期样本沿用各自的动作上限。"""
    budget = dict(config["budget"])
    return {
        "max_total_actions": sample.max_steps
        if sample.tier == "long"
        else int(budget["max_total_actions"]),
        "wall_clock_s": int(budget["wall_clock_s"]),
        "timeout": int(budget["wall_clock_s"]),
        "max_episodes": int(budget["max_episodes"]),
    }


def sample_timeout(sample: EvalSample, config: Mapping[str, Any]) -> int:
    """返回 solver 子进程应使用的该样本进程时限。"""
    return derive_sample_budget(sample, config)["timeout"]


__all__ = ["derive_sample_budget", "sample_timeout"]
