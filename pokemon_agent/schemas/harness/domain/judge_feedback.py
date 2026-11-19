"""`JudgeFeedback`：本层上一次判定的模型结论与理由。

`review_and_judge` 写进本层 state，下一次 `plan_run` / `plan_episode` 原样放进
规划 / 拆解请求（`docs/web_reviewer/spec.md` §4.6）。走 state 不走 trace：
plan 只读 state 与记忆。
"""

from __future__ import annotations

from .judgement import Judgement


class JudgeFeedback(Judgement):
    """一次本层判定：done / why 表示模型裁决与理由。"""


__all__ = ["JudgeFeedback"]
