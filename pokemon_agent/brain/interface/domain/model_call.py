"""`ModelCall`：**brain 方言里的**一次模型调用账。

## 为什么 brain 有自己的一份

`brain` 是第三方模块的视角（铁律 2）：它不认识 tool 层，也不认识 harness。
"这次调用花了多少 token、为什么没成"是 brain 必须交出来的东西——但它交出来的
**是自己方言里的形状**，跟别人怎么用无关。此前这个类寄居在
`providers/interface/`，导致 brain 方言里出现了一个"别人的类型"（spec
§9.2 记着这条欠账："把它收进 brain 是单独一轮的事"）——这一轮就是那一轮。

tool 层的 `ModelCall`（`schemas/harness/communication/ModelCall.py`）是
**另一个类**：两者字段此刻恰好一样，但**语义归属不同**——

| | brain 的这一份 | tool 层的那一份 |
|---|---|---|
| 谁产出 | `Brain` 六个方法 | `BrainTool` 的循环 / `world` 的裸 dict |
| 谁消费 | `BrainTool`（转成自己那份） | `trace` 渲染层（摊平成 payload） |

**为什么不共用同一个类**：共用意味着 `brain` 要 import `tools.interface`，
一条横向依赖（`brain → tools`），而铁律 2 规定依赖方向只有
`brain → interfaces ← harness`。字段相同不代表类型相同——语义边界比代码
重复更值钱，而重复只有三个字段。

**没有 `attempt`**：它属于"这是第几次尝试"，由账在重试链上的**位置**回答
（0914 跟进删——连 tool 层那份的 `with_attempt()` 盖章也一并撤了）。

## 为什么大脑要把账"交出来"而不是自己记

**只有 Harness 写 trace。** 大脑是被调用方：它返回结果和账单，
由 Harness 翻译成事件。规则只有一句：**谁控制循环，谁记账。**
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field
from typing_extensions import TypedDict


class ModelCallPayload(TypedDict, total=False):
    """一次模型调用实际产生的账目字段。"""

    __pydantic_config__ = ConfigDict(extra="forbid", strict=True)

    provider: str
    model: str
    ok: bool
    raw: str
    prompt: str
    images: list[str]
    started_at: float
    ended_at: float
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    reasoning_tokens: int
    timeout_s: float
    reasoning_content: str
    normalizations: list[str]
    thinking_override: bool | None
    warn_output_truncated: int
    warn_json_extra_ignored: int
    warn_images_not_sent: int
    warn_summary_extra_fields: str


class ModelCall(BaseModel):
    """brain 一次模型调用留下的账，外加它成没成。

    **不可变值语义**（Pydantic frozen 模型，改动一律用 `model_copy`）——
    重试循环里每一条账都要独立留档。
    """

    model_config = ConfigDict(frozen=True)

    payload: ModelCallPayload = Field(
        default_factory=dict,
        description="token 四件套、`ok`（这次调用成没成）、原始输出（`raw`）、"
        "thinking 开启且供应商返回时的思考正文（`reasoning_content`）、"
        "实际发给模型的文本输入（`prompt`）、**实际发给模型的图**"
        "（`images`，PNG data URI 列表——发给什么存什么，原样留档）、"
        "这次调用的真实起止 `started_at`/`ended_at`（float，2026-09-27 双时刻定案——"
        "随渲染进 trace 封套，成为排序与延迟统计的依据）。"
        "**失败的调用也要有**——它同样烧了钱，"
        "而 `raw`/`prompt` 让你改进解析器之后能离线重算，不必再花 token 重跑。"
        "布尔与数值以原生类型传递，由 trace 门面在落盘时转换为账本标量。",
    )
    error_kind: str = Field(
        default="",
        description="失败类型（ParseFailure / IllegalAction…）。"
        "空串表示这次成功了。**单独一列**：聚合失败模式时不必去解析 error 字符串",
    )
    error: str = Field(default="", description="失败详情，一句话")


__all__ = ["ModelCall"]
