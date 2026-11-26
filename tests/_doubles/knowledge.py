"""Write source Markdown knowledge fixtures for read-path tests."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from pokemon_agent.knowledge.atom_format import render_atom, sidecar_path, split_title
from pokemon_agent.schemas.memory import KnowledgeRecord
from pokemon_agent.schemas.memory.datastore.knowledge_atom import Atom


def seed_knowledge(root: Path, record: KnowledgeRecord) -> str:
    """Write a K1 source record under the supplied memory root and return its UUID."""
    directory = root / "knowledge_memory"
    directory.mkdir(parents=True, exist_ok=True)
    record_id = uuid4().hex
    if record.text.startswith("## "):
        title, body = split_title(record.text)
    else:
        title, body = "Notes", record.text
    path = directory / f"{record_id}.md"
    write_test_atom(
        path,
        Atom(
            uuid=record_id,
            title=title,
            topic=record.topic,
            source=record.source,
            scene=[],
            overlay=[],
            action=[],
            evidence=[],
            verified="unverified",
            origin=[],
            body=body,
        ),
    )
    return record_id


def write_test_atom(path: Path, atom: Atom) -> Path:
    """Write both files for a static knowledge test record."""
    markdown, sidecar = render_atom(atom)
    path.write_bytes(markdown)
    sidecar_path(path).write_bytes(sidecar)
    return path
