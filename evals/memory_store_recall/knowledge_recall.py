"""冻结知识检索的只读评测入口。"""

from __future__ import annotations

import argparse
import hashlib
import os
from collections import Counter, defaultdict
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from statistics import mean
from typing import Literal

from pydantic import BaseModel, Field

from evals.dataset.io import read_models
from evals.paths import REPO_ROOT

from .compare import retrieval_metrics

TOP_K = 5
DATASET = Path(__file__).parent / "dataset" / "v20261120_knowledge"
KNOWLEDGE = REPO_ROOT / "memory" / "knowledge_memory"


class SampleRef(BaseModel):
    dataset: str
    sample_id: str
    layer: Literal["run", "task"]


class QueryFrame(BaseModel):
    query_id: str
    sample_ref: SampleRef
    scene: str
    overlay: str
    map_id: int | None
    goal: str
    query_text: str = Field(min_length=1)
    excluded_topics: list[str]


class Relevance(BaseModel):
    atom_uuid: str
    grade: Literal["must", "helpful"]


class KnowledgeQuery(QueryFrame):
    relevant: list[Relevance]
    gaps: list[str]
    note: str


class RecallHit(BaseModel):
    atom_uuid: str
    content: str


Recall = Callable[[str, int], Sequence[RecallHit]]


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


class QueryResult(BaseModel):
    query_id: str
    hits: list[RecallHit]
    must: list[str]
    recall_at_5: float | None
    mrr: float | None
    knowledge_chars: int


class Gap(BaseModel):
    query_id: str
    descriptions: list[str]


class Hub(BaseModel):
    atom_uuid: str
    topic: str
    query_count: int
    rate: float


class Metrics(BaseModel):
    query_count: int
    scored_query_count: int
    recall_at_5: float | None
    mrr: float | None
    mean_knowledge_chars: float
    max_knowledge_chars: int
    hubs: list[Hub]
    gap_query_count: int
    gap_count: int


class RecallReport(BaseModel):
    overall: Metrics
    by_layer: dict[str, Metrics]
    by_topic: dict[str, Metrics]
    gaps: list[Gap]
    queries: list[QueryResult]


class KnowledgeRecallSolver:
    """用注入的有序检索回调评测知识原子，保留每条查询的得分依据。"""

    def __init__(self, recall: Recall) -> None:
        self._recall = recall

    def evaluate(
        self, queries: Sequence[KnowledgeQuery], atom_topics: Mapping[str, str]
    ) -> RecallReport:
        """评测唯一 ID 的非空查询集；未知原子、重复 ID 或召回失败时显式报错。"""
        if not queries or len({query.query_id for query in queries}) != len(queries):
            raise ValueError("queries must be nonempty and have unique IDs")
        rows: list[QueryResult] = []
        layers: defaultdict[str, list[QueryResult]] = defaultdict(list)
        topics: defaultdict[str, list[QueryResult]] = defaultdict(list)
        gaps = {query.query_id: query.gaps for query in queries if query.gaps}
        for query in queries:
            row, topic_rows = self._evaluate_query(query, atom_topics)
            rows.append(row)
            layers[query.sample_ref.layer].append(row)
            for topic, topic_row in topic_rows.items():
                topics[topic].append(topic_row)
        return RecallReport(
            overall=_summarize(rows, atom_topics, gaps),
            by_layer={
                name: _summarize(group, atom_topics, gaps) for name, group in sorted(layers.items())
            },
            by_topic={
                name: _summarize(group, atom_topics, gaps) for name, group in sorted(topics.items())
            },
            gaps=[Gap(query_id=query_id, descriptions=items) for query_id, items in gaps.items()],
            queries=rows,
        )

    def _evaluate_query(
        self, query: KnowledgeQuery, atom_topics: Mapping[str, str]
    ) -> tuple[QueryResult, dict[str, QueryResult]]:
        gold_topics: defaultdict[str, list[str]] = defaultdict(list)
        must: list[str] = []
        for label in query.relevant:
            topic = atom_topics[label.atom_uuid]
            if topic not in query.excluded_topics:
                relevant = gold_topics[topic]
                if label.grade == "must":
                    relevant.append(label.atom_uuid)
                    must.append(label.atom_uuid)
        hits = list(self._recall(query.query_text, TOP_K))[:TOP_K]
        ranked = [hit.atom_uuid for hit in hits]
        if len(set(ranked)) != len(ranked) or any(
            atom_topics[atom] in query.excluded_topics for atom in ranked
        ):
            raise ValueError(f"invalid recall ranking for {query.query_id}")
        row = _score(query.query_id, hits, ranked, must)
        return row, {
            topic: _score(query.query_id, hits, ranked, relevant)
            for topic, relevant in gold_topics.items()
        }


def _score(query_id: str, hits: list[RecallHit], ranked: list[str], must: list[str]) -> QueryResult:
    recall, rank = retrieval_metrics(ranked, must, TOP_K) if must else (None, None)
    return QueryResult(
        query_id=query_id,
        hits=hits,
        must=must,
        recall_at_5=recall,
        mrr=rank,
        knowledge_chars=sum(len(hit.content) for hit in hits),
    )


def _summarize(
    rows: list[QueryResult], topics: Mapping[str, str], gaps: Mapping[str, Sequence[str]]
) -> Metrics:
    counts = Counter(hit.atom_uuid for row in rows for hit in row.hits)
    hubs = [
        Hub(atom_uuid=atom, topic=topics[atom], query_count=count, rate=count / len(rows))
        for atom, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:TOP_K]
    ]
    recalls = [row.recall_at_5 for row in rows if row.recall_at_5 is not None]
    ranks = [row.mrr for row in rows if row.mrr is not None]
    lengths = [row.knowledge_chars for row in rows]
    return Metrics(
        query_count=len(rows),
        scored_query_count=len(recalls),
        recall_at_5=mean(recalls) if recalls else None,
        mrr=mean(ranks) if ranks else None,
        mean_knowledge_chars=mean(lengths),
        max_knowledge_chars=max(lengths),
        hubs=hubs,
        gap_query_count=sum(row.query_id in gaps for row in rows),
        gap_count=sum(len(gaps.get(row.query_id, ())) for row in rows),
    )


def read_library(source: Path) -> dict[str, LibraryAtom]:
    """以 frontmatter UUID 标识原子，并对 CRLF 归一后的完整文件求哈希。"""
    atoms: dict[str, LibraryAtom] = {}
    for path in sorted(source.glob("*.md")):
        content = path.read_bytes().replace(b"\r\n", b"\n")
        opening, header, _ = content.split(b"---\n", 2)
        if opening:
            raise ValueError(f"missing opening frontmatter delimiter: {path}")
        atom = AtomHeader.model_validate_json(header)
        if atom.uuid in atoms:
            raise ValueError(f"duplicate atom UUID: {atom.uuid}")
        atoms[atom.uuid] = LibraryAtom(
            uuid=atom.uuid, metadata=atom.metadata, sha256=hashlib.sha256(content).hexdigest()
        )
    if not atoms:
        raise ValueError(f"no knowledge atoms found in {source}")
    return atoms


def _run_service(
    queries: Sequence[KnowledgeQuery], atoms: Mapping[str, LibraryAtom], source: Path
) -> RecallReport:
    from evals.common.eval_services import eval_services
    from pokemon_agent.mcpclient.client import McpClient, mcp_endpoint
    from pokemon_agent.mcpclient.memory_local import MemoryTool
    from pokemon_agent.mcpclient.memory_tool import MemoryMcpTool
    from pokemon_agent.schemas.harness import FromHarnessToMemoryToolRecallReq
    from pokemon_agent.settings import load_config

    if os.environ.get("MCP_MEMORY_SERVER_URL"):
        raise ValueError("clear MCP_MEMORY_SERVER_URL to start an isolated evaluation service")
    groups: defaultdict[tuple[str, ...], list[KnowledgeQuery]] = defaultdict(list)
    for query in queries:
        groups[tuple(sorted(set(query.excluded_topics)))].append(query)
    atom_topics = {key: atom.metadata.topic for key, atom in atoms.items()}
    rankings: dict[str, Sequence[RecallHit]] = {}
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
                    response = tool.recall(
                        FromHarnessToMemoryToolRecallReq(query=query.query_text, limit=TOP_K)
                    )
                    rankings[query.query_id] = [
                        RecallHit(atom_uuid=item.uuid, content=item.content)
                        for item in response.items
                    ]
            finally:
                client.stop()
    ordered_rankings = (rankings[query.query_id] for query in queries)
    solver = KnowledgeRecallSolver(lambda _query_text, _limit: next(ordered_rankings))
    return solver.evaluate(queries, atom_topics)


def main() -> None:
    """校验冻结数据与知识库，运行隔离服务并输出 JSON。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--knowledge-source", type=Path, default=KNOWLEDGE)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    queries = read_models(args.dataset / "queries.jsonl", KnowledgeQuery)
    manifest = LibraryManifest.model_validate_json(
        (args.dataset / "manifest.json").read_text(encoding="utf-8")
    )
    atoms = read_library(args.knowledge_source)
    if {uuid: atom.sha256 for uuid, atom in atoms.items()} != manifest.library_snapshot:
        raise ValueError("knowledge source does not match the dataset library snapshot")
    report = _run_service(queries, atoms, args.knowledge_source.resolve())
    args.output.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
