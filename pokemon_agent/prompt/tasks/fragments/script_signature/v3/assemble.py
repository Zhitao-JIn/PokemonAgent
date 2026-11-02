"""脚本签名排版 v3；按项显示类型、默认值与参数说明。"""

import json
from pathlib import Path

from ....interfaces.assembly import Compose
from .params import ScriptSignatureParams

_LABELS = json.loads(Path(__file__).with_name("prompt.md").read_text(encoding="utf-8"))


def assemble(params: ScriptSignatureParams, compose: Compose) -> str:
    """Render each input parameter as a separate prompt item."""
    entry = params.entry
    if not entry.params:
        return _LABELS["empty"]
    parts = [_parameter_line(p.name, p.type, p.default, p.description) for p in entry.params]
    return _LABELS["header"] + "".join(parts)


def _parameter_line(name: str, kind: str, default: str | int | None, description: str) -> str:
    """Render one schema property and its human-readable meaning."""
    value = "" if default is None else _LABELS["default"].format(repr(default))
    line = _LABELS["parameter"].format(name, kind, value)
    return line + (_LABELS["description"].format(description) if description else "")
