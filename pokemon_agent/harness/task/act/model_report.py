"""为模型与记忆投影工具报告。"""

import copy

from pokemon_agent.schemas.harness.communication.script import (
    ScriptToolReport,
)


def model_report(report: ScriptToolReport) -> ScriptToolReport:
    """返回独立副本；不修改 trace 使用的原报告。"""
    result = copy.deepcopy(report)
    return result
