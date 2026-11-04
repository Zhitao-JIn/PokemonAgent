"""为模型与记忆投影工具报告。"""

import copy
import json
from typing import Any


def model_report(report: dict[str, Any]) -> dict[str, Any]:
    """返回独立副本；不修改 trace 使用的原报告。"""
    result = copy.deepcopy(report)
    return result
