"""按模板渲染预算素材。"""

import json
from pathlib import Path
from types import MappingProxyType

from ....interfaces.assembly import Compose
from .params import BudgetParams

_LABELS = MappingProxyType(
    json.loads(Path(__file__).with_name("prompt.md").read_text(encoding="utf-8"))
)


def assemble(params: BudgetParams, compose: Compose) -> str:
    """按请求的粒度呈现额度；空素材使用模板中的说明。"""
    if not params.entries:
        return _LABELS["empty"]
    lines = []
    for entry in params.entries:
        remaining = entry.remaining
        if params.style == "compact" and remaining is not None:
            remaining = f"{remaining:.2f}"
        lines.append(
            _LABELS[params.style].format(
                kind=_LABELS[entry.kind],
                scope=entry.scope,
                unit=entry.unit,
                source=entry.source,
                limit=entry.limit if entry.limit is not None else _LABELS["unlimited"],
                used=entry.used,
                remaining=remaining if remaining is not None else _LABELS["unlimited"],
            )
        )
    return "\n".join(lines)
