"""读取冻结起点，生成 run 和 task 层的知识检索查询。"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from collections.abc import Iterator, Sequence
from pathlib import Path

from pyboy.utils import PyBoyException
from pydantic import BaseModel, TypeAdapter

from evals.agent_goal_run.dataset import loader
from evals.agent_goal_run.dataset.schemas import EvalSample
from evals.dataset.errors import DatasetError
from evals.dataset.io import read_models
from evals.memory_store_recall.knowledge_recall import (
    DATASET,
    KNOWLEDGE,
    BlacklistEntry,
    DuplicateQueryId,
    KnowledgeQuery,
    LibraryManifest,
    QueryFrame,
    Relevance,
    SampleRef,
    read_blacklist,
    read_library,
    validate_literals,
    validate_references,
)
from evals.memory_store_recall.knowledge_sweep import Category
from evals.paths import REPO_ROOT
from pokemon_agent.harness.knowledge_query import build_knowledge_query
from pokemon_agent.world import FrameObservation, PyBoyWorld
from scripts.freeze_knowledge_keyframes import (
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


class Annotation(BaseModel):
    query_id: str
    category: Category
    category_literal: str | None = None
    relevant: list[Relevance]
    gaps: list[str]
    note: str


class ExtraQuery(BaseModel):
    """人工设定目标及其起点；客观字段仍由构造脚本取帧。"""

    query_id: str
    sample_ref: SampleRef
    goal: str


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


def observe_state(world: PyBoyWorld, path: Path, digest: str) -> FrameObservation:
    """读取已核哈希的存档并通过共用观测器获取一帧。"""
    state = state_bytes(path, digest)
    try:
        world.reset(start_state=state)
    except (OSError, PyBoyException) as error:
        raise SimulatorLoadFailure(f"{path}: {error}") from error
    return world.perceive_task().observation


def keyframe_queries(world: PyBoyWorld, directory: Path, dataset: str) -> Iterator[QueryFrame]:
    """从冻结状态重读 query 所依赖的事实，按目标顺序给同帧查询编号。"""
    for record in read_records(directory / "keyframes.json"):
        state = directory / "keyframes" / f"{record.frame_id}.state"
        observation = observe_state(world, state, record.state_sha256)
        if FrameFacts.from_observation(observation) != record.expected:
            raise DatasetError(f"KeyframeObservationMismatch: {record.frame_id}")
        ref = SampleRef(dataset=dataset, sample_id=record.frame_id, layer="keyframe")
        for number, goal in enumerate(record.goals, 1):
            yield query_frame(f"{dataset}/{record.frame_id}/{number}", ref, observation, goal)


def merge_annotations(queries: list[QueryFrame], labels: list[Annotation]) -> list[KnowledgeQuery]:
    """按 query ID 合并完整标注，拒绝缺行、重复行与非法类别。"""
    by_id = {label.query_id: label for label in labels}
    if len(by_id) != len(labels):
        raise DuplicateQueryId("duplicate annotation query_id")
    if set(by_id) != {query.query_id for query in queries}:
        raise DatasetError("annotation IDs must match the generated query IDs exactly")
    return [
        KnowledgeQuery(
            **query.model_dump(), **by_id[query.query_id].model_dump(exclude={"query_id"})
        )
        for query in queries
    ]


def write_new(path: Path, text: str) -> None:
    """以 UTF-8/LF 写新产物；目标已存在时抛出 FileExistsError。"""
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(text)


def main() -> None:
    """生成客观字段，可按指定快照时间合并人工标注并输出 manifest。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    outputs = parser.add_mutually_exclusive_group(required=True)
    outputs.add_argument("--output", type=Path)
    outputs.add_argument("--dataset", type=Path, help=f"输出版本目录，例如 {DATASET.name}")
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--built-at")
    parser.add_argument("--expand", action="store_true", help="合并 917 的四个来源并去重")
    parser.add_argument("--keyframes", type=Path, help="含冻结清单与存档的目录")
    parser.add_argument("--dataset-name", help="关键帧查询的数据集身份，独立于输出路径")
    parser.add_argument("--extra-queries", type=Path, help="读取 /extra/ 查询的目标与起点")
    parser.add_argument("--base", type=Path, help="核对保留的旧版查询并沿用其标注")
    parser.add_argument("--blacklist", type=Path, help="复制并校验输入黑名单")
    args = parser.parse_args()
    output = args.dataset / "queries.jsonl" if args.dataset else args.output
    manifest_path = args.manifest or (output.with_name("manifest.json") if args.dataset else None)
    blacklist_path = output.with_name("blacklist.json")
    if args.annotations and not (manifest_path and args.built_at):
        parser.error("--annotations requires --built-at and --dataset or --manifest")
    if not args.annotations and (manifest_path or args.built_at or args.blacklist):
        parser.error("dataset freeze, --manifest, --built-at and --blacklist require --annotations")
    destinations = [output, manifest_path, blacklist_path if args.annotations else None]
    paths = [path.resolve() for path in destinations if path is not None]
    if len(set(paths)) != len(paths) or any(path.exists() for path in paths):
        raise FileExistsError(f"freeze destinations must be distinct new files: {paths}")
    if args.keyframes and not args.dataset_name:
        parser.error("--keyframes requires --dataset-name")
    args.scratch.mkdir(parents=True, exist_ok=True)
    rom = args.scratch / "rom"
    with (REPO_ROOT / "assets" / "rom").open("rb") as source, rom.open("xb") as destination:
        shutil.copyfileobj(source, destination)
    extras = read_extras(args.extra_queries)
    versions = (*VERSIONS, *EXPANSION) if args.expand else VERSIONS
    queries = list(
        build_queries(
            rom,
            versions=versions,
            extras=extras,
            keyframes=args.keyframes,
            dataset_name=args.dataset_name,
            dedup=args.expand,
        )
    )
    baseline = read_models(args.base, KnowledgeQuery) if args.base else []
    validate_baseline(queries, baseline)
    if args.annotations:
        freeze_dataset(
            queries,
            read_models(args.annotations, Annotation),
            args.blacklist,
            args.built_at,
            output,
            manifest_path,
            baseline=baseline,
        )
    else:
        write_new(output, "".join(row.model_dump_json() + "\n" for row in queries))


def read_extras(source: Path | None) -> list[ExtraQuery]:
    """只将 /extra/ 记录作为人工目标输入。"""
    if source is None:
        return []
    return [
        row
        for row in read_models(source, ExtraQuery)
        if row.query_id.startswith(f"{row.sample_ref.dataset}/{row.sample_ref.sample_id}/extra/")
    ]


def validate_baseline(frames: list[QueryFrame], baseline: list[KnowledgeQuery]) -> None:
    """对保留下来的旧 ID 逐项复核客观字段。"""
    previous = {row.query_id: row for row in baseline}
    for frame in frames:
        old = previous.get(frame.query_id)
        if old is not None and frame != QueryFrame.model_validate(old.model_dump()):
            raise DatasetError(f"BaselineFrameMismatch: {frame.query_id}")


def freeze_dataset(
    frames: list[QueryFrame],
    annotations: list[Annotation],
    blacklist_source: Path | None,
    built_at: str,
    output: Path,
    manifest_path: Path,
    *,
    baseline: Sequence[KnowledgeQuery] = (),
) -> None:
    """校验全部冻结输入后，写出查询、快照与评测黑名单。"""
    atoms = read_library(KNOWLEDGE)
    manifest = LibraryManifest(
        library_snapshot={uuid: atom.sha256 for uuid, atom in atoms.items()},
        built_at=built_at,
        head=subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
        ).strip(),
    )
    frame_ids = {frame.query_id for frame in frames}
    supplied = {label.query_id for label in annotations}
    labels = [
        Annotation.model_validate(row.model_dump())
        for row in baseline
        if row.query_id in frame_ids - supplied
    ]
    queries = merge_annotations(frames, [*annotations, *labels])
    if blacklist_source is not None and not blacklist_source.is_file():
        raise DatasetError(f"blacklist source missing: {blacklist_source}")
    blacklist = read_blacklist(blacklist_source) if blacklist_source is not None else []
    validate_references(queries, atoms, blacklist)
    validate_literals(queries, atoms)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_new(output, "".join(row.model_dump_json() + "\n" for row in queries))
    write_new(manifest_path, manifest.model_dump_json(indent=2) + "\n")
    serialized = TypeAdapter(list[BlacklistEntry]).dump_json(blacklist, indent=2).decode("utf-8")
    write_new(output.with_name("blacklist.json"), serialized + "\n")


if __name__ == "__main__":
    main()
