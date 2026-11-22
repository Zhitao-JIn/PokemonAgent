"""冻结知识检索的只读评测入口。"""

from __future__ import annotations

import argparse
import hashlib
import os
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from time import perf_counter

from pydantic import BaseModel, TypeAdapter, ValidationError

from evals.dataset.errors import DatasetError
from evals.dataset.io import read_models
from evals.paths import REPO_ROOT

from .knowledge_sweep import (
    TOP_K,
    BlacklistStats,
    QueryResult,
    RecallReport,
    build_report,
    score_query,
)
from .knowledge_sweep import BlacklistEntry as BlacklistEntry
from .knowledge_sweep import KnowledgeQuery as KnowledgeQuery
from .knowledge_sweep import QueryFrame as QueryFrame
from .knowledge_sweep import RecallHit as RecallHit
from .knowledge_sweep import Relevance as Relevance
from .knowledge_sweep import SampleRef as SampleRef

DATASET = Path(__file__).parent / "dataset" / "v20261122_knowledge"
KNOWLEDGE = REPO_ROOT / "memory" / "knowledge_memory"


class DuplicateQueryId(DatasetError):
    """同一轮评测重复提供了查询 ID。"""


class UnknownAtomUUID(DatasetError):
    """金标、黑名单或返回项引用了快照之外的原子。"""


Recall = Callable[[str, int], Sequence[RecallHit]]
Clock = Callable[[], float]


class LibraryManifest(BaseModel):
    library_snapshot: dict[str, str]
    built_at: str
    head: str


class AtomTopic(BaseModel):
    topic: str


class AtomHeader(BaseModel):
    uuid: str
    metadata: AtomTopic


class LibraryAtom(AtomHeader):
    sha256: str
    text: str


def read_blacklist(path: Path) -> list[BlacklistEntry]:
    """读取可选黑名单；缺文件表示空，其他错误抛 DatasetError。"""
    try:
        return TypeAdapter(list[BlacklistEntry]).validate_json(path.read_bytes())
    except FileNotFoundError:
        return []
    except (OSError, ValidationError) as error:
        raise DatasetError(f"cannot read blacklist {path}: {error}") from error


def validate_references(
    queries: Sequence[KnowledgeQuery],
    known_atoms: Mapping[str, object],
    blacklist: Sequence[BlacklistEntry] = (),
) -> None:
    """在检索之前拒绝空集、重复 ID、重复金标与快照之外的引用。"""
    if not queries:
        raise DatasetError("queries must be nonempty")
    seen: set[str] = set()
    for query in queries:
        if query.query_id in seen:
            raise DuplicateQueryId(query.query_id)
        seen.add(query.query_id)
        identities = {label.atom_uuid for label in query.relevant}
        if len(identities) != len(query.relevant):
            raise DatasetError(f"duplicate relevance labels: {query.query_id}")
        if missing := identities - known_atoms.keys():
            raise UnknownAtomUUID(f"query {query.query_id}: {sorted(missing)}")
    if missing := {entry.atom_uuid for entry in blacklist} - known_atoms.keys():
        raise UnknownAtomUUID(f"blacklist: {sorted(missing)}")


def validate_literals(queries: Sequence[KnowledgeQuery], atoms: Mapping[str, LibraryAtom]) -> None:
    """核对专名字面出现在 must 原子的正文或标签。"""
    for query in queries:
        if query.category_literal is not None:
            must = next(label for label in query.relevant if label.grade == "must")
            if query.category_literal not in atoms[must.atom_uuid].text:
                raise DatasetError(f"category_literal_atom_mismatch: {query.query_id}")


class KnowledgeRecallSolver:
    """用注入的有序检索回调评测知识原子。"""

    def __init__(self, recall: Recall, *, clock: Clock = perf_counter) -> None:
        self._recall = recall
        self._clock = clock

    def evaluate(
        self,
        queries: Sequence[KnowledgeQuery],
        atom_topics: Mapping[str, str],
        blacklist: Sequence[BlacklistEntry] = (),
        *,
        latency_by_query: Mapping[str, float] | None = None,
    ) -> RecallReport:
        """评测非空查询集，保留输入顺序；检索失败直接传播。"""
        validate_references(queries, atom_topics, blacklist)
        rows: list[QueryResult] = []
        layers: defaultdict[str, list[QueryResult]] = defaultdict(list)
        topics: defaultdict[str, list[QueryResult]] = defaultdict(list)
        gaps = {query.query_id: query.gaps for query in queries if query.gaps}
        exclusions = BlacklistStats(excluded_hits=0, affected_query_ids=[], excluded_must=0)
        for query in queries:
            started = self._clock()
            hits = list(self._recall(query.query_text, TOP_K)[:TOP_K])
            latency = (
                (self._clock() - started) * 1000
                if latency_by_query is None
                else latency_by_query[query.query_id]
            )
            row, topic_rows = _evaluate_query(
                query, hits, latency, atom_topics, blacklist, exclusions
            )
            rows.append(row)
            layers[query.sample_ref.layer].append(row)
            for topic, topic_row in topic_rows.items():
                topics[topic].append(topic_row)
        return build_report(rows, layers, topics, atom_topics, gaps, exclusions)


def _evaluate_query(
    query: KnowledgeQuery,
    returned: list[RecallHit],
    latency: float,
    atom_topics: Mapping[str, str],
    blacklist: Sequence[BlacklistEntry],
    exclusions: BlacklistStats,
) -> tuple[QueryResult, dict[str, QueryResult]]:
    """应用样本级排除并按原子 topic 建立评分视图。"""
    ranked = {hit.atom_uuid for hit in returned}
    if missing := ranked - atom_topics.keys():
        raise UnknownAtomUUID(f"ranking {query.query_id}: {sorted(missing)}")
    if len(ranked) != len(returned) or any(
        atom_topics[atom] in query.excluded_topics for atom in ranked
    ):
        raise DatasetError(f"invalid recall ranking for {query.query_id}")
    sample = f"{query.sample_ref.dataset}/{query.sample_ref.sample_id}"
    blocked = {
        entry.atom_uuid
        for entry in blacklist
        if entry.sample_ids == "*" or sample in entry.sample_ids
    }
    hits = [hit for hit in returned if hit.atom_uuid not in blocked]
    removed = [label for label in query.relevant if label.atom_uuid in blocked]
    excluded_hits = len(returned) - len(hits)
    if excluded_hits or removed:
        exclusions.affected_query_ids.append(query.query_id)
        exclusions.excluded_hits += excluded_hits
        exclusions.excluded_must += sum(label.grade == "must" for label in removed)
    kept = [
        label
        for label in query.relevant
        if label not in removed and atom_topics[label.atom_uuid] not in query.excluded_topics
    ]
    must = [label.atom_uuid for label in kept if label.grade == "must"]
    helpful = [label.atom_uuid for label in kept if label.grade == "helpful"]
    row = score_query(query.query_id, query.category, hits, must, helpful, latency)
    row.observed_scores = [hit.score for hit in returned]
    return row, {
        topic: score_query(
            query.query_id,
            query.category,
            hits,
            [atom for atom in must if atom_topics[atom] == topic],
            [atom for atom in helpful if atom_topics[atom] == topic],
            latency,
        )
        for topic in {atom_topics[label.atom_uuid] for label in kept}
    }


def read_library(source: Path) -> dict[str, LibraryAtom]:
    """以 frontmatter UUID 为键，并对 CRLF 归一后的完整文件求哈希。"""
    atoms: dict[str, LibraryAtom] = {}
    for path in sorted(source.glob("*.md")):
        try:
            content = path.read_bytes().replace(b"\r\n", b"\n")
            opening, header, body = content.split(b"---\n", 2)
            if opening:
                raise ValueError("missing opening frontmatter delimiter")
            atom = AtomHeader.model_validate_json(header)
            text = header.decode("utf-8") + body.decode("utf-8")
        except (OSError, ValueError) as error:
            raise DatasetError(f"invalid knowledge atom {path}: {error}") from error
        if atom.uuid in atoms:
            raise DatasetError(f"duplicate atom UUID: {atom.uuid}")
        sha256 = hashlib.sha256(content).hexdigest()
        atoms[atom.uuid] = LibraryAtom(**atom.model_dump(), sha256=sha256, text=text)
    if not atoms:
        raise DatasetError(f"no knowledge atoms found in {source}")
    return atoms


def _run_service(
    queries: Sequence[KnowledgeQuery],
    atoms: Mapping[str, LibraryAtom],
    source: Path,
    blacklist: Sequence[BlacklistEntry],
    *,
    clock: Clock = perf_counter,
) -> RecallReport:
    """先分组采集 MCP 召回，再按原始查询顺序生成评测报告。"""
    from evals.common.eval_services import eval_services
    from pokemon_agent.mcpclient.client import McpClient, mcp_endpoint
    from pokemon_agent.mcpclient.memory_local import MemoryTool
    from pokemon_agent.mcpclient.memory_tool import MemoryMcpTool
    from pokemon_agent.schemas.harness import FromHarnessToMemoryToolRecallReq
    from pokemon_agent.settings import load_config

    if os.environ.get("MCP_MEMORY_SERVER_URL"):
        raise DatasetError("clear MCP_MEMORY_SERVER_URL to start an isolated evaluation service")
    groups: defaultdict[tuple[str, ...], list[KnowledgeQuery]] = defaultdict(list)
    for query in queries:
        groups[tuple(sorted(set(query.excluded_topics)))].append(query)
    atom_topics = {key: atom.metadata.topic for key, atom in atoms.items()}
    rankings: dict[str, list[RecallHit]] = {}
    latencies: dict[str, float] = {}
    timeout = load_config().config.services.mcp_request_timeout_s
    for exclusions, group in groups.items():
        with eval_services(
            world=False,
            memory=True,
            knowledge_source=source,
            knowledge_exclude_topics=list(exclusions),
            export_env=False,
        ) as env:
            client = McpClient(mcp_endpoint(env["MCP_MEMORY_SERVER_URL"]), request_timeout=timeout)
            client.start()
            try:
                tool = MemoryTool(MemoryMcpTool(client))
                for query in group:
                    request = FromHarnessToMemoryToolRecallReq(query=query.query_text, limit=TOP_K)
                    started = clock()
                    response = tool.recall(request)
                    latencies[query.query_id] = (clock() - started) * 1000
                    rankings[query.query_id] = [
                        RecallHit(atom_uuid=item.uuid, content=item.content, score=item.score)
                        for item in response.items
                    ]
            finally:
                client.stop()
    ordered_rankings = (rankings[query.query_id] for query in queries)
    solver = KnowledgeRecallSolver(lambda _text, _limit: next(ordered_rankings))
    return solver.evaluate(queries, atom_topics, blacklist, latency_by_query=latencies)


def main() -> None:
    """校验冻结数据与知识库，运行隔离服务并输出 JSON。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--knowledge-source", type=Path, default=KNOWLEDGE)
    parser.add_argument("--blacklist", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifests = read_models(args.dataset / "manifest.json", LibraryManifest, json_lines=False)
    if not manifests:
        raise DatasetError(f"empty manifest: {args.dataset / 'manifest.json'}")
    atoms = read_library(args.knowledge_source)
    if {uuid: atom.sha256 for uuid, atom in atoms.items()} != manifests[0].library_snapshot:
        raise DatasetError("knowledge source does not match the dataset library snapshot")
    queries = read_models(args.dataset / "queries.jsonl", KnowledgeQuery)
    blacklist = read_blacklist(args.blacklist or args.dataset / "blacklist.json")
    validate_references(queries, atoms, blacklist)
    validate_literals(queries, atoms)
    report = _run_service(queries, atoms, args.knowledge_source.resolve(), blacklist)
    args.output.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
