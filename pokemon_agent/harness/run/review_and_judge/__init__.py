"""`review_and_judge` 格：**收结算 → 盖章 → 人审 → 补记忆章**（原 `review`）。

单文件格：单元就是 `review_and_judge.py`。首轮 `outcome` 为 None 时机械空转
（循环由本格起圈，第一圈还没有结算可审）。
"""

from .review_and_judge import review_and_judge

__all__ = ["review_and_judge"]
