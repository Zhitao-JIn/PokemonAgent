"""组合脚本收集整个调用树的逐键观察，外层结果不遗漏准备与恢复阶段。"""

from collections.abc import Callable
from dataclasses import replace
from functools import wraps
from typing import Any

from .control_flow import ScriptResult
from .interface import WorldConsole


def capture_script(function: Callable[..., ScriptResult]) -> Callable[..., ScriptResult]:
    """包装目录中的脚本；调用方提供独立 console，异常透传并清理临时缓冲。"""

    @wraps(function)
    def execute(console: WorldConsole, **arguments: Any) -> ScriptResult:  # noqa: ANN401
        start = len(console.step_observations)
        console.script_depth += 1
        try:
            result = function(console, **arguments)
            captured = console.step_observations[start:]
            observations = captured if captured else result.observations
            return replace(
                result,
                observations=[
                    observation.model_copy(update={"step": index})
                    for index, observation in enumerate(observations, start=1)
                ],
            )
        finally:
            console.script_depth -= 1
            if console.script_depth == 0:
                console.step_observations.clear()

    return execute
