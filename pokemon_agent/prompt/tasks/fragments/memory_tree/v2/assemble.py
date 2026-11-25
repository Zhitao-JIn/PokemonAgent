"""Render a flat list of returned notes."""

import json
from pathlib import Path

from ....interfaces.assembly import Compose
from ....records import BackgroundNoteRecord, TreeNodeRecord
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


def _stored_records(node: TreeNodeRecord, compose: Compose) -> list[str]:
    records = []
    if node.body is not None:
        records.append(compose("memory_records", MemoryParams(mode="plain", entries=[node.body])))
    for child in node.children:
        records.extend(_stored_records(child, compose))
    return records


def assemble(params: MemoryTreeParams, compose: Compose) -> str:
    records = []
    for item in params.nodes:
        if isinstance(item, BackgroundNoteRecord):
            records.append(_note(item, compose))
        else:
            records.extend(_stored_records(item, compose))
    return "\n\n".join(records) or _LABELS["empty"]
