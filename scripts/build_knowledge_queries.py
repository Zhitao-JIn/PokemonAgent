"""读取冻结起点，生成 run 和 task 层的知识检索查询。"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

from pydantic import BaseModel

from evals.agent_goal_run.dataset import loader
from evals.agent_goal_run.dataset.schemas import EvalSample
from evals.dataset.io import read_models
from evals.memory_store_recall.knowledge_recall import (
    KNOWLEDGE,
    KnowledgeQuery,
    LibraryManifest,
    QueryFrame,
    Relevance,
    SampleRef,
    read_library,
)
from evals.paths import REPO_ROOT
from pokemon_agent.harness.knowledge_query import build_knowledge_query
from pokemon_agent.world import FrameObservation, PyBoyWorld

VERSIONS = ("v20261028_short_frozen", "v20261028_mid", "v20261028_long")


class Annotation(BaseModel):
    query_id: str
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


def merge_annotations(
    queries: list[QueryFrame], labels: list[Annotation], manifest: LibraryManifest
) -> list[KnowledgeQuery]:
    """按 query ID 合并完整标注，拒绝缺行、重复行与快照外的原子。"""
    by_id = {label.query_id: label for label in labels}
    if len(by_id) != len(labels) or set(by_id) != {query.query_id for query in queries}:
        raise ValueError("annotation IDs must match the generated query IDs exactly")
    result: list[KnowledgeQuery] = []
    for query in queries:
        label = by_id[query.query_id]
        identities = {entry.atom_uuid for entry in label.relevant}
        if (
            len(identities) != len(label.relevant)
            or not identities <= manifest.library_snapshot.keys()
        ):
            raise ValueError(f"invalid atom references for {query.query_id}")
        result.append(
            KnowledgeQuery(
                **query.model_dump(), relevant=label.relevant, gaps=label.gaps, note=label.note
            )
        )
    return result


def write_jsonl(path: Path, rows: list[QueryFrame] | list[KnowledgeQuery]) -> None:
    """按输入顺序写 UTF-8 JSONL，每条查询一行。"""
    path.write_text(
        "".join(row.model_dump_json() + "\n" for row in rows), encoding="utf-8", newline="\n"
    )


def main() -> None:
    """生成客观字段，可按指定快照时间合并人工标注并输出 manifest。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--built-at")
    args = parser.parse_args()
    if args.annotations and not (args.manifest and args.built_at):
        parser.error("--annotations requires --manifest and --built-at")
    if not args.annotations and (args.manifest or args.built_at):
        parser.error("--manifest and --built-at require --annotations")
    args.scratch.mkdir(parents=True, exist_ok=True)
    rom = Path(shutil.copyfile(REPO_ROOT / "assets" / "rom", args.scratch / "rom"))
    queries = list(build_queries(rom))
    if args.annotations:
        manifest = LibraryManifest(
            library_snapshot={uuid: atom.sha256 for uuid, atom in read_library(KNOWLEDGE).items()},
            built_at=args.built_at,
            head=subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
            ).strip(),
        )
        labels = read_models(args.annotations, Annotation)
        write_jsonl(args.output, merge_annotations(queries, labels, manifest))
        args.manifest.write_text(
            manifest.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    else:
        write_jsonl(args.output, queries)


if __name__ == "__main__":
    main()
