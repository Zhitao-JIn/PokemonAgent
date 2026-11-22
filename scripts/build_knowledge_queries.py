"""读取冻结起点，生成 run 和 task 层的知识检索查询。"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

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

VERSIONS = ("v20261028_short_frozen", "v20261028_mid", "v20261028_long")


class Annotation(BaseModel):
    query_id: str
    category: Category
    category_literal: str | None = None
    relevant: list[Relevance]
    gaps: list[str]
    note: str


def sample_queries(sample: EvalSample, observation: FrameObservation) -> Iterator[QueryFrame]:
    """逐条拼装冻结查询，task ID 保留 episode 与 task 的原始顺序。"""
    prefix = f"{sample.dataset_version}/{sample.sample_id}"
    context = dict(
        scene=observation.scene.value,
        overlay=observation.facts.overlay_value,
        map_id=observation.place.map_id if observation.place is not None else None,
        excluded_topics=[],
    )
    yield QueryFrame(
        query_id=f"{prefix}/run",
        sample_ref=SampleRef(
            dataset=sample.dataset_version, sample_id=sample.sample_id, layer="run"
        ),
        goal=sample.goal,
        query_text=build_knowledge_query(observation, sample.goal),
        **context,
    )
    for episode_index, episode in enumerate(sample.goals, 1):
        for task_index, task in enumerate(episode.tasks, 1):
            yield QueryFrame(
                query_id=f"{prefix}/task/{episode_index}/{task_index}",
                sample_ref=SampleRef(
                    dataset=sample.dataset_version, sample_id=sample.sample_id, layer="task"
                ),
                goal=task.goal,
                query_text=build_knowledge_query(observation, task.goal),
                **context,
            )


def build_queries(rom: Path) -> Iterator[QueryFrame]:
    """用独立 ROM 副本读取存档，确保模拟器的存储写入留在调用方临时目录。"""
    world = PyBoyWorld(str(rom), watch=False, speed=0)
    try:
        for version in VERSIONS:
            for sample in loader.load(version):
                start = loader.DATASET_DIR / version / sample.start.source_state
                world.reset(start_state=start.read_bytes())
                yield from sample_queries(sample, world.perceive_task().observation)
    finally:
        world.stop()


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
    args.scratch.mkdir(parents=True, exist_ok=True)
    rom = Path(shutil.copyfile(REPO_ROOT / "assets" / "rom", args.scratch / "rom"))
    queries = list(build_queries(rom))
    if args.annotations:
        freeze_dataset(
            queries, args.annotations, args.blacklist, args.built_at, output, manifest_path
        )
    else:
        write_new(output, "".join(row.model_dump_json() + "\n" for row in queries))


def freeze_dataset(
    frames: list[QueryFrame],
    annotations: Path,
    blacklist_source: Path | None,
    built_at: str,
    output: Path,
    manifest_path: Path,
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
    queries = merge_annotations(frames, read_models(annotations, Annotation))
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
