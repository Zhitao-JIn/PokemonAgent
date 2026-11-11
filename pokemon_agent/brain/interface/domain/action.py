"""从大脑吐出的动作（`Action`）：一个按键或一次脚本调用。"""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator

from .script_call import ScriptCall


class Action(BaseModel):
    """从大脑吐出的动作，恰好是一个按键或一个脚本调用。"""

    key: str | None = Field(default=None, min_length=1, description="按键名")
    script: ScriptCall | None = Field(
        default=None, description="脚本调用（名字 + 参数）；按键时为 None"
    )

    @model_validator(mode="after")
    def _one_shape(self) -> Action:
        """Require exactly one non-empty action representation."""
        if (self.key is not None) == (self.script is not None):
            raise ValueError("Action 必须恰好是单个按键或脚本调用之一")
        return self

    def describe(self) -> str:
        """返回适合写入 trace 和记忆的动作文本。"""
        if self.script is not None:
            args = ", ".join(f"{k}={v}" for k, v in self.script.args.items())
            return f"script:{self.script.name}({args})"
        assert self.key is not None, "key action must have a key"
        return self.key
