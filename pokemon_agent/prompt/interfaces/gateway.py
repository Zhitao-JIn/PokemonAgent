"""调用方消费的版本化文本渲染能力。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from pydantic import BaseModel

if TYPE_CHECKING:
    from ..gateway import RenderedPrompt


class PromptRenderer(Protocol):
    """按注册名称与类型化素材渲染版本化文本。"""

    def render(self, task: str, params: BaseModel) -> RenderedPrompt:
        """返回非空文本和版本；注册表或模板错误向调用方抛出。

        调用方须传已注册任务及其匹配的参数类型。
        """
        ...
