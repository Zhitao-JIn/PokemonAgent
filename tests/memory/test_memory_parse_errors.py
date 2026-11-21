"""Invalid persisted records fail with their kind and UUID."""

from __future__ import annotations

from pathlib import Path

import pytest
from _doubles.memory import DeterministicEmbedder, OverlapReranker

from pokemon_agent.memory import MemoryRecordParseError
from pokemon_agent.memory.recall import MemoryCapability
from tests._doubles.meilisearch_server import fake_knowledge_store


def test_index_raises_with_kind_and_uuid_for_an_invalid_record(tmp_path: Path) -> None:
    capability = MemoryCapability(
        DeterministicEmbedder(),
        OverlapReranker(),
        memory_root=tmp_path,
        knowledge_store=fake_knowledge_store(tmp_path),
        fuse_multiplier=3,
        fuse_floor=10,
    )
    record_id = capability._store("act").put(
        metadata={
            "run_id": "r1",
            "episode_id": "e1",
            "task_id": "t1",
            "task_goal_id": "tg1",
            "step": "1",
        },
        payload={"invalid": True},
    )

    with pytest.raises(MemoryRecordParseError, match=f"act memory record {record_id}") as caught:
        capability.index({"task_id": "t1"})

    assert caught.value.kind == "act"
    assert caught.value.uuid == record_id
