"""示范离线查询生成的确定性与冻结关键帧事实校验。"""

from hashlib import sha256
from pathlib import Path

import pytest

from evals.dataset.errors import DatasetError
from evals.memory_store_recall.knowledge_recall import (
    DuplicateQueryId,
    SampleRef,
)
from pokemon_agent.world import FrameObservation, TaskPerceived
from scripts.build_knowledge_queries import write_new
from scripts.knowledge_keyframes import FrameFacts, InputStep, KeyframeRecord
from scripts.knowledge_query_generation import (
    QueryWorld,
    deduplicate,
    keyframe_queries,
    query_frame,
)


class FakeWorld:
    """只返回注入的观测，不启动模拟器。"""

    def __init__(self, observation: FrameObservation) -> None:
        self.observation = observation
        self.loaded_state: bytes | None = None

    def reset(self, *, start_state: bytes | None = None) -> None:
        self.loaded_state = start_state

    def perceive_task(self) -> TaskPerceived:
        return TaskPerceived(observation=self.observation, frame_png="")


def walk_observation() -> FrameObservation:
    """构造用于离线查询的确定性内存观测。"""
    return FrameObservation.model_validate(
        {"step": 0, "scene": "walk", "facts": {"overlay": "none"}, "done": False}
    )


def test_query_frame_is_deterministic_for_the_same_observation() -> None:
    """相同目标与画面生成相同的结构化查询和 query_text。"""
    reference = SampleRef(dataset="v20261127_knowledge", sample_id="offline", layer="keyframe")
    observation = walk_observation()

    first = query_frame("offline/query/1", reference, observation, "在草里走动")
    second = query_frame("offline/query/1", reference, observation, "在草里走动")

    assert first == second
    assert first.query_text


def test_deduplicate_rejects_repeated_source_query_ids() -> None:
    """重复来源 ID 显式失败，避免静默丢弃一条查询。"""
    reference = SampleRef(dataset="v20261127_knowledge", sample_id="offline", layer="keyframe")
    query = query_frame("offline/query/1", reference, walk_observation(), "在草里走动")

    with pytest.raises(DuplicateQueryId, match="duplicate source query_id"):
        deduplicate([("same-state", query), ("same-state", query)])


def test_query_jsonl_writer_keeps_utf8_lf_and_new_file_semantics(tmp_path: Path) -> None:
    """查询写出为一条 UTF-8/LF 记录，并拒绝覆盖已有目标。"""
    reference = SampleRef(dataset="v20261127_knowledge", sample_id="offline", layer="keyframe")
    query = query_frame("offline/query/1", reference, walk_observation(), "在草里走动")
    destination = tmp_path / "queries.jsonl"
    serialized = query.model_dump_json() + "\n"

    write_new(destination, serialized)

    assert destination.read_bytes() == serialized.encode("utf-8")
    with pytest.raises(FileExistsError):
        write_new(destination, serialized)


def test_keyframe_queries_reject_facts_that_disagree_with_the_manifest(tmp_path: Path) -> None:
    """冻结状态由替身世界观测；与清单不符时查询构造失败。"""
    world: QueryWorld = FakeWorld(walk_observation())
    directory = write_mismatched_keyframe(tmp_path)

    with pytest.raises(DatasetError, match="KeyframeObservationMismatch: kf_wild_grass"):
        list(keyframe_queries(world, directory, "offline"))

    assert isinstance(world, FakeWorld)
    assert world.loaded_state == b"frame-state"


def write_mismatched_keyframe(directory: Path) -> Path:
    """写入临时关键帧清单与存档，供事实不匹配路径使用。"""
    state = b"frame-state"
    facts = FrameFacts(scene="battle", overlay="none", map_id=None)
    record = KeyframeRecord(
        frame_id="kf_wild_grass",
        source_state="source.state",
        source_sha256=sha256(b"source").hexdigest(),
        inputs=[InputStep(button="up", frames=1)],
        expected=facts,
        goals=["在草里走动"],
        state_sha256=sha256(state).hexdigest(),
        byte_identical=True,
    )
    (directory / "keyframes").mkdir(parents=True)
    (directory / "keyframes" / "kf_wild_grass.state").write_bytes(state)
    (directory / "keyframes.json").write_text(f"[{record.model_dump_json()}]", encoding="utf-8")
    return directory
