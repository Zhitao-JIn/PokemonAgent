"""预算策略账的正文渲染；复用 trace 信封，不增加事件字段。"""

from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendBudgetReq,
)
from pokemon_agent.trace import EventType

from .render import Rendered


def budget_record(req: FromHarnessToTraceToolAppendBudgetReq) -> Rendered:
    """以原有字段渲染预算跳过原因和节点。"""
    return Rendered(EventType.LIFECYCLE, req.kind, {"reason": req.reason, "node": req.node})
