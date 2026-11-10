"""Knowledge records seeded through the memory store contract for read-path tests."""

from __future__ import annotations

from pokemon_agent.memory import MemoryStorePort
from pokemon_agent.schemas.memory import KnowledgeRecord


def seed_knowledge(store: MemoryStorePort, record: KnowledgeRecord) -> str:
    """Write a typed knowledge record into the same store used by recall."""
    return store.put(
        metadata={"source": record.source, "topic": record.topic},
        payload={},
        text=record.text,
    )
