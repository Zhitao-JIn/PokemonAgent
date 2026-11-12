"""`models` 段：每条模型链路的型号、温度、输出上限与单请求超时。

链路名对应 text（决策 choose）、judge、summary、plan（规划与拆解）与 retrieve 五个位置。
型号名前缀决定厂商（表在 `brain/providers.py`），这里只存名字。
"""

from typing import Literal

from pydantic import Field

from .base import Section

ThinkingNode = Literal[
    "run.plan",
    "run.judge",
    "run.summarize",
    "episode.decompose",
    "episode.judge",
    "episode.summarize",
    "task.choose",
    "task.judge",
    "task.summarize",
    "run.select_expansion",
]


class ModelLink(Section):
    """一条链路的模型选型。`timeout_s` 是 provider 的单请求 socket 超时。

    `thinking` 与 `cache_marker` 必须显式提供。`cache_marker` 声明静态文字与本次材料的
    分界，None 不设置显式断点；其他厂商的自动缓存不消费这个字段。
    """

    model: str = Field(min_length=1)
    temperature: float = Field(ge=0, le=2, allow_inf_nan=False)
    max_tokens: int = Field(gt=0)
    timeout_s: float = Field(gt=0, allow_inf_nan=False)
    thinking: bool
    cache_marker: str | None = Field(min_length=1)


class ModelsConfig(Section):
    """模型链路与节点thinking覆盖；后者只覆盖开关，不改变型号及其他超参。"""

    text: ModelLink
    judge: ModelLink
    summary: ModelLink
    plan: ModelLink
    retrieve: ModelLink
    json_mode: bool
    node_thinking: dict[ThinkingNode, bool] = Field(default_factory=dict)
    """模型调用节点的独立开关；未配置时继承对应链路，未知节点与非布尔值拒绝。"""
