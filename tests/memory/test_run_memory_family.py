"""假检索 provider 下的 run 落盘、等值召回和整库恢复。"""

from pathlib import Path

import pytest
from pydantic import ValidationError

from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.schemas.memory import EpisodeMemory, RunMemory
from tests._doubles.meilisearch_server import fake_knowledge_store


class _FakeEmbedder:
    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] * 4 for _ in texts]


class _FakeReranker:
    def rerank(self, query: str, documents: list[str]) -> list[float]:
        return [0.0] * len(documents)


def _capability(root: Path) -> MemoryCapability:
    return MemoryCapability(
        _FakeEmbedder(),
        _FakeReranker(),
        root,
        knowledge_store=fake_knowledge_store(root),
        fuse_multiplier=3,
        fuse_floor=10,
    )


def _run(run_id: str = "r1") -> RunMemory:
    return RunMemory(
        run_id=run_id,
        run_goal="通关 道馆｜目标",
        episodes=3,
        succeeded=2,
        summary="完成两局。",
        markdown="# 运行总结\n完成两局。",
        quality_score=0.5,
        quality_rationale="示例",
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        campaign_id="default",
        acts_used=0,
        termination="",
        reason="",
        summary_source="llm",
    )


def _episode(
    run_id: str, episode_id: str, run_goal: str, episode_goal_id: str = "g1"
) -> EpisodeMemory:
    return EpisodeMemory(
        run_id=run_id,
        episode_id=episode_id,
        run_goal=run_goal,
        episode_goal_id=episode_goal_id,
        goal="走到门口",
        steps=1,
        summary="到了。",
        markdown="到了。",
        quality_score=0.5,
        quality_rationale="示例",
        pointers=[],
        index={"headline": "", "keys": [], "evidence": []},
        acts_used=0,
        termination="",
        reason="",
        summary_source="llm",
    )


def _put_episode_for_recall_test(capability: MemoryCapability, memory: EpisodeMemory) -> None:
    capability._store("episode").put(
        metadata={
            "run_id": memory.run_id,
            "episode_id": memory.episode_id,
            "run_goal": memory.run_goal,
            "episode_goal_id": memory.episode_goal_id,
            "success": str(memory.success),
            "quality_score": f"{memory.quality_score:.2f}",
            "scene": "|".join(memory.applicable_scenes),
        },
        payload=memory.model_dump(exclude={"markdown"}),
        text=memory.markdown,
    )


def test_run_memory_round_trips_through_memorize_and_expand(tmp_path: Path) -> None:
    capability = _capability(tmp_path)
    memory = _run()

    stored = capability.memorize([{"kind": "run", "payload": memory.model_dump()}])
    items, missing = _capability(tmp_path).expand([stored[0]["uuid"]])

    assert len(items) == 1
    assert items[0]["uuid"] == stored[0]["uuid"]
    assert items[0]["kind"] == "run"
    assert items[0]["score"] is None
    assert items[0]["content"] == memory.markdown
    assert items[0]["payload"] == memory.model_dump(exclude={"markdown"})
    assert missing == []


def test_run_memory_requires_campaign_id_and_indexes_it(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="campaign_id"):
        RunMemory.model_validate(_run().model_dump(exclude={"campaign_id"}))
    capability = _capability(tmp_path)
    memory = _run().model_copy(update={"campaign_id": "c1"})

    stored = capability.memorize([{"kind": "run", "payload": memory.model_dump()}])
    record = capability._store("run").get(stored[0]["uuid"])

    assert record is not None and record[0]["campaign_id"] == "c1"


def test_run_index_rows_can_be_filtered_by_episode_goal_identity(
    tmp_path: Path,
) -> None:
    capability = _capability(tmp_path)
    episodes = [
        _episode("r10", "e2", "目标"),
        _episode("r2", "e10", "不同总目标"),
        _episode("r2", "e2", "目标"),
        _episode("r1", "e1", "其他"),
        _episode("r2", "other-goal", "目标", "g2"),
        _episode("r2", "legacy", "目标", ""),
    ]
    for memory in episodes:
        _put_episode_for_recall_test(capability, memory)

    rows = capability.index({"run_id": "r2"})
    ids = [row["id"] for row in rows if row["episode_goal_id"] == "g1"]
    items, _missing = capability.expand(ids)

    assert [(item["payload"]["run_id"], item["payload"]["episode_id"]) for item in items] == [
        ("r2", "e2"),
        ("r2", "e10"),
    ]
    assert all(item["kind"] == "episode" for item in items)


@pytest.mark.parametrize("goal", ["通关 第一个 道馆", "目标｜中文 空格", " goal "])
def test_index_metadata_preserves_exact_episode_goal_identity(tmp_path: Path, goal: str) -> None:
    capability = _capability(tmp_path)
    capability.memorize(
        [
            {"kind": "episode", "payload": _episode("r1", "e1", "总", goal).model_dump()},
            {"kind": "episode", "payload": _episode("r1", "e2", "总", goal + "别的").model_dump()},
        ]
    )

    capability = _capability(tmp_path)
    rows = capability.index({"run_id": "r1"})
    items, _missing = capability.expand(
        [row["id"] for row in rows if row["episode_goal_id"] == goal]
    )

    assert len(items) == 1
    assert items[0]["payload"]["episode_goal_id"] == goal


def test_episode_goal_identity_lookup_requires_run_identity(tmp_path: Path) -> None:
    capability = _capability(tmp_path)

    with pytest.raises(AssertionError, match="unsupported index scope"):
        capability.index({"episode_goal_id": "g1"})


def test_episode_goal_filtering_happens_after_single_run_index(tmp_path: Path) -> None:
    capability = _capability(tmp_path)
    capability.memorize(
        [
            {"kind": "episode", "payload": _episode("r1", "e1", "总", "g1").model_dump()},
            {"kind": "episode", "payload": _episode("r1", "e2", "总", "g2").model_dump()},
        ]
    )

    rows = capability.index({"run_id": "r1"})
    items, _missing = capability.expand([row["id"] for row in rows])

    assert [item["payload"]["episode_id"] for item in items] == ["e1", "e2"]


def test_run_goal_text_is_rejected_as_an_episode_scope(tmp_path: Path) -> None:
    capability = _capability(tmp_path)

    with pytest.raises(AssertionError, match="scope"):
        capability.index({"run_goal": "目标"})


def test_recall_runs_hint_lists_every_run_memory_and_no_episode(tmp_path: Path) -> None:
    capability = _capability(tmp_path)
    capability.memorize(
        [{"kind": "run", "payload": _run(run_id).model_dump()} for run_id in ("r10", "r2", "r1")]
    )
    capability.memorize([{"kind": "episode", "payload": _episode("r1", "e1", "目标").model_dump()}])

    rows = capability.index({"campaign_id": "default"})
    items, _missing = capability.expand([row["id"] for row in rows])

    assert [item["payload"]["run_id"] for item in items] == ["r1", "r2", "r10"]
    assert all(item["kind"] == "run" for item in items)
