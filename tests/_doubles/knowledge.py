"""Write source Markdown knowledge fixtures for read-path tests."""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from pokemon_agent.schemas.memory import KnowledgeRecord


def seed_knowledge(root: Path, record: KnowledgeRecord) -> str:
    """Write a K1 source record under the supplied memory root and return its UUID."""
    directory = root / "knowledge_memory"
    directory.mkdir(parents=True, exist_ok=True)
    record_id = uuid4().hex
    frontmatter = {
        "uuid": record_id,
        "metadata": {"source": record.source, "topic": record.topic},
        "payload": {},
    }
    serialized = json.dumps(frontmatter, ensure_ascii=False, indent=2)
    (directory / f"{record_id}.md").write_text(
        f"---\n{serialized}\n---\n{record.text}\n", encoding="utf-8"
    )
    return record_id
