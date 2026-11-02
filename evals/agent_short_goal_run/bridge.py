"""bridge —— 项目 ↔ inspect 翻译层（spec2 §二）。

v1 落两件事：
1. `EvalSample`（`evals/agent_short_goal_run/dataset/schemas.py`）
   → inspect `Sample` 的字段翻译（R3）；
2. 将完整 `EvalSample` 放入 task metadata，供 scorer 校验输入；
3. run_id 命名（`run_id_for`，re-export 自 runner/one——每个 time 使用 `#t<n>` 后缀）。

每个 time 的 trace 事件由 solver 收集后随 `TaskRunBundle` 直接交给 scorer。
"""

from __future__ import annotations

from inspect_ai.dataset import Sample

from evals.agent_short_goal_run.dataset.schemas import EvalSample
from evals.agent_short_goal_run.solver.runner.one import run_id_for
from evals.paths import REPO_ROOT  # noqa: F401 —— run-one 断言的仓库根

__all__ = ["run_id_for", "sample_to_inspect", "samples_to_dataset"]


def sample_to_inspect(sample: EvalSample, times: int) -> Sample:
    """`EvalSample` → inspect `Sample`：prompt = goal，target = success_criteria。

    决策要用到的样本身份全部进 metadata（View 钻取 + Langfuse 定位的接线点）。
    """
    return Sample(
        input=sample.goal,
        target=sample.success_criteria,
        id=sample.sample_id,
        metadata={
            "sample_id": sample.sample_id,
            "dataset_version": sample.dataset_version,
            "category": sample.category,
            "max_steps": sample.max_steps,
            "check_id": sample.check_id or "",
            "times": times,
            "eval_sample": sample.model_dump(mode="json"),
        },
    )


def samples_to_dataset(samples: list[EvalSample], times: int) -> list[Sample]:
    """样本表 → inspect 数据集（保序）；评分所需样本契约随 task 输入传递。"""
    return [sample_to_inspect(sample, times) for sample in samples]
