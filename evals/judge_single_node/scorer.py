"""冻结单节点 judge 样本的确定性决策指标。"""

import json

from deepeval.metrics import BaseMetric
from deepeval.test_case import LLMTestCase


class DecisionMatch(BaseMetric):
    """只核对 judge 的决策标签，不用另一模型评价 judge。"""

    def __init__(self, threshold: float = 1.0) -> None:
        self.threshold = threshold
        self.evaluation_model = None
        self.async_mode = False
        self.strict_mode = False

    def measure(self, test_case: LLMTestCase) -> float:
        """要求输入输出为 JSON；格式损坏时直接失败。"""
        actual = json.loads(test_case.actual_output)
        expected = json.loads(test_case.expected_output)
        self.score = 1.0 if actual["decision"] == expected["decision"] else 0.0
        self.reason = f"decision={actual['decision']}，预期={expected['decision']}"
        self.success = self.score >= self.threshold
        return self.score

    def is_successful(self) -> bool:
        """返回本次决策标签比较是否通过。"""
        return self.error is None and self.score is not None and self.score >= self.threshold

    @property
    def __name__(self) -> str:
        """DeepEval 原生汇总列名。"""
        return "decision_match"
