"""Render a flat list of returned notes."""

import json
from pathlib import Path

from ....interfaces.assembly import Compose
from ....records import BackgroundNoteRecord
from ..memory_records.params import MemoryParams
from .params import MemoryTreeParams

_LABELS = json.loads(Path(__file__).with_name("prompt.md").read_text(encoding="utf-8"))


def _note(note: BackgroundNoteRecord, compose: Compose) -> str:
    if not note.scope:
        return note.text
    header = _LABELS["note"].format(title=note.title or note.id)
    scope = _LABELS["scope"].format(scope=note.scope)
    if note.memory is None:
        body = note.text
    else:
        body = compose("memory_records", MemoryParams(mode="plain", entries=[note.memory]))
    return "\n".join((header, scope, body))




def assemble(params: MemoryTreeParams, compose: Compose) -> str:
    return "\n\n".join(_note(note, compose) for note in params.nodes) or _LABELS["empty"]
