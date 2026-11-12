"""单能力脑评测的装配：只造被测那一条链路，型号由评测参数覆盖，其余全取保底配置。"""

from __future__ import annotations

from typing import Literal

from pokemon_agent.direct.brain_tool import BrainTool
from pokemon_agent.settings import load_config


def single_link_brain(
    link: Literal["text", "judge", "summary", "plan"],
    model: str,
    *,
    thinking: bool | None = None,
) -> BrainTool:
    """按保底配置造只含 `link` 的 `BrainTool`，可覆盖型号与 thinking 开关。"""
    app = load_config().config
    overrides: dict[str, str | bool] = {"model": model}
    if thinking is not None:
        overrides["thinking"] = thinking
    chosen = getattr(app.models, link).model_copy(update=overrides)
    return BrainTool.build(
        links=(link,),
        models=app.models.model_copy(update={link: chosen}),
        prompt_registry=app.prompt.registry,
        retry=app.retry,
        image_cap=app.memory.scope_image_cap,
    )


__all__ = ["single_link_brain"]
