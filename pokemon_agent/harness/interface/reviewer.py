"""`Reviewer`：人与图之间的那扇门，负责对规划表单插话。

**判据只有一条**（`docs/reviewer/spec.md`）：人不满意的那个东西，
是**多字段结构体**（→ 插话）还是**单一结论**（→ 审）。

人只对 LLM 返回的多字段结构体说一句"不对"（可不说），由 LLM 带着这句重填。
落点只在 plan 格（`plan_run` / `plan_episode`）。

**"接管（人自己按键）"不存在**：`act` 要处理的 `Action` 字段多，人填不了，
所以它也是插话——人**从不手填任何字段**。

**两种机制都是阻塞的**：图停下来、把东西亮给人、等人说完（或直接跳过）再继续。
远程适配器在调用期间等待独立复核进程答复。

协议由消费方 harness 声明；远程实现位于 `reviewer_link/`，通过单跳 WS 连接独立复核进程。
测试假件与 `NullReviewer` 实现同一个协议。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pokemon_agent.schemas.harness import (
    FromHarnessToReviewerInjectReq,
    FromHarnessToReviewerInjectResp,
)


@runtime_checkable
class Reviewer(Protocol):
    """人在环里的插话动作：对规划表单给出一句反馈。"""

    def inject(self, req: FromHarnessToReviewerInjectReq) -> FromHarnessToReviewerInjectResp:
        """**插话**：把一张表单亮给人，收一句反馈。

        req：给人看的说明 + 那个结构体本体。
        后置条件：`resp.text` 是人说的话，**空串 = 人没有意见**（这是常态，不是失败）；
            没人答（超时 / 断连 / 无人值守）时 `text=""`、`answered=False`。
            实现**不重问 LLM**——"带着这句重问"是调用方节点的事（`plan_run` / `plan_episode`）。
        不抛异常：超时阈值由实现自己定。
        """
        ...

__all__ = ["Reviewer"]
