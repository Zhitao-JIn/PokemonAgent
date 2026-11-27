"""从冻结起点、补充目标和关键帧构造知识检索查询。"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Protocol

from pyboy.utils import PyBoyException
from pydantic import BaseModel

from evals.agent_goal_run.dataset import loader
from evals.agent_goal_run.dataset.schemas import EvalSample
from evals.dataset.errors import DatasetError
from evals.dataset.io import read_models
from evals.memory_store_recall.knowledge_recall import (
    DuplicateQueryId,
    QueryFrame,
    SampleRef,
)
from pokemon_agent.harness.knowledge_query import build_knowledge_query
from pokemon_agent.world import FrameObservation, PyBoyWorld, TaskPerceived
from scripts.knowledge_keyframes import (
    FrameFacts,
    SimulatorLoadFailure,
    read_records,
    state_bytes,
)

VERSIONS = ("v20261028_short_frozen", "v20261028_mid", "v20261028_long")
EXPANSION = (
    "v20261101_mid_frozen_v2",
    "v20261102_mid_frozen",
    "v20261102_short_frozen_v4",
    "v20261103_mid_composition",
)


class ExtraQuery(BaseModel):
    """人工设定目标及其起点；客观字段仍由构造脚本取帧。"""

    query_id: str
    sample_ref: SampleRef
    goal: str


class QueryWorld(Protocol):
    """提供查询构造所需的存档加载与内存观测。"""

    def reset(self, *, start_state: bytes | None = None) -> None:
        """加载给定状态；不可加载时抛出异常。"""
        ...

    def perceive_task(self) -> TaskPerceived:
        """返回当前帧的内存观测。"""
        ...


def query_frame(
    query_id: str, ref: SampleRef, observation: FrameObservation, goal: str
) -> QueryFrame:
    """用运行期入口为指定帧与目标生成客观字段。"""
    return QueryFrame(
        query_id=query_id,
        sample_ref=ref,
        goal=goal,
        query_text=build_knowledge_query(observation, goal),
        **FrameFacts.from_observation(observation).model_dump(),
        excluded_topics=[],
    )


def sample_queries(sample: EvalSample, observation: FrameObservation) -> Iterator[QueryFrame]:
    """逐条拼装冻结查询，task ID 保留 episode 与 task 的原始顺序。"""
    prefix = f"{sample.dataset_version}/{sample.sample_id}"
    yield query_frame(
        f"{prefix}/run",
        SampleRef(dataset=sample.dataset_version, sample_id=sample.sample_id, layer="run"),
        observation,
        sample.goal,
    )
    for episode_index, episode in enumerate(sample.goals, 1):
        for task_index, task in enumerate(episode.tasks, 1):
            yield query_frame(
                f"{prefix}/task/{episode_index}/{task_index}",
                SampleRef(dataset=sample.dataset_version, sample_id=sample.sample_id, layer="task"),
                observation,
                task.goal,
            )


def deduplicate(rows: list[tuple[str, QueryFrame]]) -> list[QueryFrame]:
    """按原样目标与起点哈希去重，版本日期最新者优先，同日保留首次出现。"""
    if len({row.query_id for _, row in rows}) != len(rows):
        raise DuplicateQueryId("duplicate source query_id")
    winners: dict[tuple[str, str], QueryFrame] = {}
    for state_hash, row in rows:
        key = (row.goal, state_hash)
        previous = winners.get(key)
        if previous is None or row.sample_ref.dataset[:9] > previous.sample_ref.dataset[:9]:
            winners[key] = row
    return list(winners.values())


def build_queries(
    rom: Path,
    *,
    versions: Sequence[str] = VERSIONS,
    extras: Sequence[ExtraQuery] = (),
    keyframes: Path | None = None,
    dataset_name: str | None = None,
    dedup: bool = False,
) -> Iterator[QueryFrame]:
    """核对各起点，从运行期观测向上合并样本、人工目标及脚本冻结的中途画面。"""
    indexed: dict[tuple[str, str], list[ExtraQuery]] = {}
    for extra in extras:
        ref = extra.sample_ref
        indexed.setdefault((ref.dataset, ref.sample_id), []).append(extra)
    try:
        world = PyBoyWorld(str(rom), watch=False, speed=0)
    except (OSError, PyBoyException) as error:
        raise SimulatorLoadFailure(f"{rom}: {error}") from error
    try:
        rows: list[tuple[str, QueryFrame]] = []
        for version in versions:
            for sample in loader.load(version):
                start = loader.DATASET_DIR / version / sample.start.source_state
                state_hash = sample.start.source_sha256
                observation = observe_state(world, start, state_hash)
                rows.extend((state_hash, row) for row in sample_queries(sample, observation))
                for extra in indexed.pop((version, sample.sample_id), []):
                    row = query_frame(extra.query_id, extra.sample_ref, observation, extra.goal)
                    rows.append((state_hash, row))
        if indexed:
            raise DatasetError(f"unknown supplementary sources: {sorted(indexed)}")
        yield from deduplicate(rows) if dedup else (row for _, row in rows)
        if keyframes is not None:
            assert dataset_name, "keyframe queries require a dataset identity"
            yield from keyframe_queries(world, keyframes, dataset_name)
    finally:
        world.stop()


def observe_state(world: QueryWorld, path: Path, digest: str) -> FrameObservation:
    """读取已核哈希的存档并通过共用观测器获取一帧。"""
    state = state_bytes(path, digest)
    try:
        world.reset(start_state=state)
    except (OSError, PyBoyException) as error:
        raise SimulatorLoadFailure(f"{path}: {error}") from error
    return world.perceive_task().observation


def keyframe_queries(world: QueryWorld, directory: Path, dataset: str) -> Iterator[QueryFrame]:
    """从冻结状态重读 query 所依赖的事实，按目标顺序给同帧查询编号。"""
    for record in read_records(directory / "keyframes.json"):
        state = directory / "keyframes" / f"{record.frame_id}.state"
        observation = observe_state(world, state, record.state_sha256)
        if FrameFacts.from_observation(observation) != record.expected:
            raise DatasetError(f"KeyframeObservationMismatch: {record.frame_id}")
        ref = SampleRef(dataset=dataset, sample_id=record.frame_id, layer="keyframe")
        for number, goal in enumerate(record.goals, 1):
            yield query_frame(f"{dataset}/{record.frame_id}/{number}", ref, observation, goal)


def read_extras(source: Path | None) -> list[ExtraQuery]:
    """只将 /extra/ 记录作为人工目标输入。"""
    if source is None:
        return []
    return [
        row
        for row in read_models(source, ExtraQuery)
        if row.query_id.startswith(f"{row.sample_ref.dataset}/{row.sample_ref.sample_id}/extra/")
    ]
