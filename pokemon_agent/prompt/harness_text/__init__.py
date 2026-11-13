"""harness 机械文案的素材、结果与渲染出口。"""

from ..tasks.harness_text.params import (
    EpisodeFacts,
    EpisodeFallbackInput,
    ErrorReasonInput,
    JudgeReasonInput,
    RunFallbackInput,
    TaskFacts,
    TaskFallbackInput,
    TaskMechanicalInput,
)
from .render import render_text

__all__ = [
    "EpisodeFacts",
    "EpisodeFallbackInput",
    "ErrorReasonInput",
    "JudgeReasonInput",
    "RunFallbackInput",
    "TaskFacts",
    "TaskFallbackInput",
    "TaskMechanicalInput",
    "render_text",
]
