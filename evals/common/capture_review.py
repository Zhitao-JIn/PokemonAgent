"""旁路记录 reviewer 的询问与结束。"""

from pathlib import Path

from pokemon_agent.harness.interface.reviewer import Reviewer
from pokemon_agent.schemas.harness import (
    FromHarnessToReviewerAuditReq,
    FromHarnessToReviewerAuditResp,
    FromHarnessToReviewerInjectReq,
    FromHarnessToReviewerInjectResp,
)

from .invocation import RecordingInvocation


class RecordedReviewer:
    """相同 Reviewer 协议；保持原请求、返回和异常。"""

    def __init__(self, inner: Reviewer, directory: Path) -> None:
        """原 reviewer 从装配好的 runtime 注入，不新建外部依赖。"""
        self._inject = RecordingInvocation(inner.inject, directory / "inject")
        self._audit = RecordingInvocation(inner.audit, directory / "audit")

    def inject(self, request: FromHarnessToReviewerInjectReq) -> FromHarnessToReviewerInjectResp:
        """记录插话等待，包括失败或未完成。"""
        return self._inject(request)

    def audit(self, request: FromHarnessToReviewerAuditReq) -> FromHarnessToReviewerAuditResp:
        """记录 judge 定案的审查等待。"""
        return self._audit(request)
