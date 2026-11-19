"""Harness 发起的单跳复核请求，qid 在重连重发中保持不变。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .FromHarnessToReviewerInjectReq import FromHarnessToReviewerInjectReq


class FromHarnessToReviewerAskMsg(BaseModel):
    """请求种类必须与信封标签一致，非法线上输入显式拒绝。"""

    model_config = ConfigDict(extra="forbid")
    msg: Literal["ask"] = "ask"
    qid: str = Field(min_length=1, max_length=128)
    op: Literal["inject"]
    req: FromHarnessToReviewerInjectReq
