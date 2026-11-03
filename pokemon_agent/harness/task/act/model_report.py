"""为模型与记忆投影工具报告；评测专用真值只保留在原始 trace。"""

import copy
import json
from typing import Any


def model_report(report: dict[str, Any]) -> dict[str, Any]:
    """返回独立副本并去除两份工具信封中的评测真值；不修改 trace 使用的原报告。"""
    result = copy.deepcopy(report)
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        _strip(structured)
    for block in result.get("content", []):
        if not isinstance(block, dict) or block.get("type") != "text":
            continue
        try:
            payload = json.loads(block["text"])
        except (json.JSONDecodeError, KeyError, TypeError):
            continue
        if isinstance(payload, dict) and _strip(payload):
            block["text"] = json.dumps(payload, ensure_ascii=False)
    return result


def _strip(envelope: dict[str, Any]) -> bool:
    """去除逐键 RAM 的评测字段，保留原有可见世界观察。"""
    data = envelope.get("data")
    if not isinstance(data, dict):
        return False
    changed = False
    for observation in data.get("observations", []):
        if (
            isinstance(observation, dict)
            and isinstance(observation.get("ram"), dict)
            and "evaluation" in observation["ram"]
        ):
            observation["ram"].pop("evaluation")
            changed = True
    return changed
