"""新 reviewer 的进程内请求样本；只构造公开模型，不调用真实依赖。"""

from _review_context import review_context

from _doubles.memory_server import act
from pokemon_agent.schemas.harness import (
    FromHarnessToReviewerInjectReq,
)
from pokemon_agent.schemas.memory import ActMemory


def inject_request(*, frames: bool = False) -> FromHarnessToReviewerInjectReq:
    """插话素材可携带三张不重复的历史帧。"""
    ctx = review_context()
    if frames:
        first, second = act(1)["payload"], act(2)["payload"]
        first.update(
            before_frame="data:image/png;base64,YQ==", after_frame="data:image/png;base64,Yg=="
        )
        second.update(
            before_frame="data:image/png;base64,Yg==", after_frame="data:image/png;base64,Yw=="
        )
        ctx.brain_input.act_memories = [
            ActMemory.model_validate(first),
            ActMemory.model_validate(second),
        ]
    return FromHarnessToReviewerInjectReq(context=ctx, prompt="请看提案", form={"goal": "next"})
