"""插话回话来源的不变式与落盘账。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

import pytest
from _fake_run import build_fake
from _review_context import review_context
from pydantic import ValidationError

from pokemon_agent.harness.interface.reviewer import Reviewer
from pokemon_agent.harness.null_reviewer import NullReviewer
from pokemon_agent.harness.reviewing import ReviewRound, ask_inject
from pokemon_agent.schemas.harness import (
    FromHarnessToReviewerInjectReq,
    FromHarnessToReviewerInjectResp,
)

ReplyBy = Literal["human", "agent", "none"]


class _TaggedReviewer:
    """用来源标签注入一份确定的回话。"""

    def __init__(self, by: ReplyBy) -> None:
        self.by = by

    def inject(self, req: FromHarnessToReviewerInjectReq) -> FromHarnessToReviewerInjectResp:
        return FromHarnessToReviewerInjectResp(text="", answered=self.by != "none", by=self.by)


def _reply(reviewer: Reviewer) -> FromHarnessToReviewerInjectResp:
    return reviewer.inject(
        FromHarnessToReviewerInjectReq(
            prompt="意见", form={}, form_kind="x", context=review_context()
        )
    )


def test_by_and_answered_invariant() -> None:
    _check_reply(_reply(NullReviewer()), "none")
    for by in ("human", "agent", "none"):
        _check_reply(_reply(_TaggedReviewer(by)), by)
    _check_invalid_replies()


def _check_reply(response: FromHarnessToReviewerInjectResp, expected: ReplyBy) -> None:
    assert response.by == expected
    assert response.answered == (response.by != "none")


def _check_invalid_replies() -> None:
    for by, answered in (("none", True), ("human", False)):
        with pytest.raises(ValidationError, match="answered must equal"):
            FromHarnessToReviewerInjectResp.model_validate(
                {"text": "", "answered": answered, "by": by}
            )
    with pytest.raises(ValidationError, match="by"):
        FromHarnessToReviewerInjectResp.model_validate({"text": "", "answered": False})


@pytest.mark.parametrize("by", ["human", "agent", "none"])
def test_review_account_records_who_answered(tmp_path: Path, by: ReplyBy) -> None:
    reviewer = _TaggedReviewer(by)
    trace = build_fake(tmp_path).trace
    meta = {"source": "plan_run", "episode_id": "r1", "task_id": "r1", "step": 0}
    rounds = ReviewRound(number=1, consecutive_agent_rounds=0, max_agent_rounds=3)
    request = FromHarnessToReviewerInjectReq(
        prompt="意见",
        form={},
        form_kind="x",
        context=review_context(),
        round=rounds.number,
        max_agent_rounds=rounds.max_agent_rounds,
    )

    ask_inject(reviewer, trace, request, meta=meta, rounds=rounds)

    events = trace.read_events({"run_id": "r1"})
    assert {event.kind for event in events} == {"review_inject"}
    content = json.loads(events[0].content)
    assert content["by"] == by
    assert content["answered"] == str(by != "none").lower()
