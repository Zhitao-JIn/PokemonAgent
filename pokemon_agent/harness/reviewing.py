"""`ask_inject`：run 与 episode 规划格共用的插话入口。

与 `sensing.py` / `judging.py` 同级的共享层：只依赖 reviewer 接口、trace 门面与 schemas，
不认识任何一层的 state。每次插话都记一笔 `review_inject`；插话可以连问多轮，
每一轮的回话都要在账上有独立一笔，人在环这一路才可审计。
账带 `answered`（人真答了还是默认值）与 `wait_s`（人花了多久）。
"""

from __future__ import annotations

import time
from typing import Any

from pokemon_agent.direct.interface import TraceToolPort
from pokemon_agent.schemas.harness import (
    FromHarnessToReviewerInjectReq,
    TraceKind,
)
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToTraceToolAppendReviewReq,
)
from pokemon_agent.schemas.harness.domain import ReviewMark

from .interface.reviewer import Reviewer
from .review_loop import ReviewRound, elicit_with_review


def ask_inject(
    reviewer: Reviewer,
    trace: TraceToolPort,
    req: FromHarnessToReviewerInjectReq,
    *,
    meta: dict[str, Any],
    rounds: ReviewRound,
) -> ReviewMark:
    """亮表并返回同一份落账素材；AI 到顶时保留原话，标 capped，意见不再生效。

    前置条件：请求中的轮次、上限与本轮上下文相同；不吞 reviewer 的异常。
    后置条件：每次询问恰落一账，人的意见和空回话不标 capped。
    """
    assert req.round == rounds.number and req.max_agent_rounds == rounds.max_agent_rounds
    asked_at = time.monotonic()
    resp = reviewer.inject(req)
    mark = ReviewMark(
        form_kind=req.form_kind,
        reply=resp.text,
        answered=resp.answered,
        by=resp.by,
        wait_s=time.monotonic() - asked_at,
        capped=bool(
            resp.text
            and resp.by == "agent"
            and rounds.consecutive_agent_rounds >= rounds.max_agent_rounds
        ),
        round=req.round,
    )
    trace.append(
        FromHarnessToTraceToolAppendReviewReq(
            kind=TraceKind.REVIEW_INJECT,
            meta=meta,
            review=mark,
        )
    )
    return mark


__all__ = ["ReviewRound", "ask_inject", "elicit_with_review"]
