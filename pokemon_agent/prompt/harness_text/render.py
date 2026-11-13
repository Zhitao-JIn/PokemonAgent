"""通过版本化 prompt 网关生成类型化 harness 文案。"""

from typing import overload

from pydantic import TypeAdapter

from ..interfaces import PromptRenderer
from ..tasks.harness_text.params import (
    EpisodeFallbackInput,
    EpisodeFallbackText,
    ErrorReasonInput,
    HarnessTextInput,
    HarnessTextOutput,
    HarnessTextParams,
    JudgeReasonInput,
    MechanicalText,
    ReasonText,
    RunFallbackInput,
    RunFallbackText,
    TaskFallbackInput,
    TaskFallbackText,
    TaskMechanicalInput,
)


@overload
def render_text(renderer: PromptRenderer, value: TaskFallbackInput) -> TaskFallbackText: ...


@overload
def render_text(renderer: PromptRenderer, value: EpisodeFallbackInput) -> EpisodeFallbackText: ...


@overload
def render_text(renderer: PromptRenderer, value: RunFallbackInput) -> RunFallbackText: ...


@overload
def render_text(renderer: PromptRenderer, value: TaskMechanicalInput) -> MechanicalText: ...


@overload
def render_text(
    renderer: PromptRenderer, value: JudgeReasonInput | ErrorReasonInput
) -> ReasonText: ...


def render_text(renderer: PromptRenderer, value: HarnessTextInput) -> HarnessTextOutput:
    """返回与素材种类一致的文案；模板或输出契约错误向调用方抛出。"""
    rendered = renderer.render("harness_text", HarnessTextParams(value=value))
    result = TypeAdapter(HarnessTextOutput).validate_json(rendered.text)
    assert result.kind == value.kind, "harness text kind must match its input"
    return result
