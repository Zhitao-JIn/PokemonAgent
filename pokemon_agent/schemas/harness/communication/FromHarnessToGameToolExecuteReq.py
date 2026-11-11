"""`FromHarnessToGameToolExecuteReq`：harness → `GameTool` 的动作执行请求。"""

from __future__ import annotations

from pydantic import BaseModel, Field

from pokemon_agent.brain.interface import Action
from pokemon_agent.world import FrameObservation


class FromHarnessToGameToolExecuteReq(BaseModel):
    """**要执行的动作 + 它所依据的那一帧观测**。

    observation 一起带上是前置检查要用的：门面会断言这个动作确实来自
    这一帧算出的动作空间。

    **执行粒度是一个键或一条脚本。** 键动作通过 `Action.key` 表达；脚本由 world 一次执行到底。
    """

    action: Action = Field(description="大脑选出的动作；执行层收到的恒为一个键或一个脚本调用")
    observation: FrameObservation = Field(description="这个动作所依据的观测")
    settle: bool = Field(
        default=True,
        description="按完之后要不要给世界一段无输入演化时间再交回控制权。"
        "单键动作与脚本动作默认是 True。**它不改变执行结果**，只决定"
        "调用方什么时候拿到控制权",
    )
