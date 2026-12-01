"""Per-query memlab retrieval, snapshot parsing, and runtime evidence."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter
from typing import Protocol

import yaml
from pydantic import BaseModel

from evals.dataset.errors import DatasetError
from evals.paths import REPO_ROOT
from pokemon_agent.knowledge.atom_format import read_atom, render_search_text

from .knowledge_sweep import TOP_K, KnowledgeQuery, RecallHit

Clock = Callable[[], float]
DEFAULT_SCRATCH_ROOT = REPO_ROOT / ".tmp" / "946" / "knowledge-recall"


class AtomTopic(BaseModel):
    topic: str


class AtomHeader(BaseModel):
    uuid: str
    metadata: AtomTopic


class LibraryAtom(AtomHeader):
    sha256: str
    text: str


class _MemlabInstance(Protocol):
    url: str
    token: str
    data_root: Path


def read_library(source: Path) -> dict[str, LibraryAtom]:
    """Read paired atoms and hash each Markdown and sidecar snapshot."""
    atoms: dict[str, LibraryAtom] = {}
    for path in sorted(source.glob("*.md")):
        try:
            files = read_atom(path)
        except (OSError, ValueError) as error:
            raise DatasetError(f"invalid knowledge atom {path}: {error}") from error
        atom = files.atom
        if atom.uuid in atoms:
            raise DatasetError(f"duplicate atom UUID: {atom.uuid}")
        atoms[atom.uuid] = LibraryAtom(
            uuid=atom.uuid,
            metadata=AtomTopic(topic=atom.topic),
            sha256=files.sha256,
            text=render_search_text(atom) + "\n\n" + atom.body,
        )
    if not atoms:
        raise DatasetError(f"no knowledge atoms found in {source}")
    return atoms


def _resolve_scratch_root(scratch_root: Path | None) -> Path:
    """Resolve an optional scratch root relative to REPO_ROOT, defaulting to 946."""
    if scratch_root is None:
        return DEFAULT_SCRATCH_ROOT
    resolved = scratch_root if scratch_root.is_absolute() else REPO_ROOT / scratch_root
    assert resolved.is_absolute(), f"scratch root must resolve to an absolute path: {resolved}"
    return resolved


def retrieve_queries(
    queries: Sequence[KnowledgeQuery],
    atoms: Mapping[str, LibraryAtom],
    source: Path,
    *,
    scratch_root: Path | None = None,
    clock: Clock = perf_counter,
    runtime_metadata: dict[str, object] | None = None,
) -> tuple[dict[str, list[RecallHit]], dict[str, float]]:
    """Retrieve each query in its own search-enabled memlab instance."""
    from pokemon_agent.settings import load_config

    timeout = load_config().config.services.mcp_request_timeout_s
    executable = os.getenv("MEMLAB_EXECUTABLE", "memlab")
    resolved_scratch_root = _resolve_scratch_root(scratch_root)
    rankings: dict[str, list[RecallHit]] = {}
    latencies: dict[str, float] = {}
    evidence_rows: list[dict[str, object]] = []
    cold_start: dict[str, object] | None = None
    for index, query in enumerate(queries):
        exclusions = tuple(sorted(set(query.excluded_topics)))
        hits, latency_ms, evidence, cold_evidence = _search_one_query(
            query,
            source,
            exclusions,
            executable=executable,
            timeout=timeout,
            clock=clock,
            measure_cold_start=index == 0,
            scratch_root=resolved_scratch_root,
        )
        rankings[query.query_id] = hits
        latencies[query.query_id] = latency_ms
        evidence_rows.append(evidence)
        if cold_evidence is not None:
            cold_start = cold_evidence
    _record_runtime_metadata(runtime_metadata, evidence_rows, cold_start)
    return rankings, latencies


def _record_runtime_metadata(
    runtime_metadata: dict[str, object] | None,
    evidence_rows: Sequence[dict[str, object]],
    cold_start: dict[str, object] | None,
) -> None:
    """Attach service isolation and first-query timing evidence when requested."""
    if runtime_metadata is None:
        return
    runtime_metadata.update(
        {
            "query_instance_count": len(evidence_rows),
            "unique_data_root_count": len({entry["data_root"] for entry in evidence_rows}),
            "instances": list(evidence_rows),
            "cold_start": cold_start,
        }
    )


def _search_one_query(
    query: KnowledgeQuery,
    source: Path,
    exclusions: Sequence[str],
    *,
    executable: str,
    timeout: float,
    clock: Clock,
    measure_cold_start: bool,
    scratch_root: Path = DEFAULT_SCRATCH_ROOT,
) -> tuple[list[RecallHit], float, dict[str, object], dict[str, object] | None]:
    """Run one isolated service lifecycle and capture its search evidence."""
    from evals.common.memlab_instance import memlab_instance

    resolved_scratch_root = _resolve_scratch_root(scratch_root)
    cold_started_at = datetime.now(UTC).isoformat() if measure_cold_start else None
    cold_started = clock() if measure_cold_start else None
    with memlab_instance(
        REPO_ROOT / "memlab_service.yaml",
        resolved_scratch_root,
        command=(executable,),
        search_enabled=True,
        knowledge_source=source,
        knowledge_exclude_topics=exclusions,
    ) as instance:
        evidence = _instance_evidence(instance, query, exclusions)
        hits, latency_ms, cold_evidence = _search_with_mcp(
            instance,
            query,
            exclusions,
            timeout,
            clock,
            cold_started_at,
            cold_started,
            measure_cold_start,
        )
        return hits, latency_ms, evidence, cold_evidence


def _instance_evidence(
    instance: _MemlabInstance, query: KnowledgeQuery, exclusions: Sequence[str]
) -> dict[str, object]:
    """Read the configured index and imported atom count from one instance."""
    instance_root = instance.data_root.parent
    service_config = yaml.safe_load((instance_root / "service.yaml").read_text(encoding="utf-8"))
    search_config = service_config["search"]
    allowed_atom_count = sum(1 for _ in (instance_root / "knowledge").glob("*.md"))
    return {
        "query_id": query.query_id,
        "sample_ref": query.sample_ref.model_dump(),
        "data_root": str(instance.data_root),
        "search_enabled": search_config["enabled"],
        "knowledge_index": search_config["knowledge_index"],
        "imported_atom_count": allowed_atom_count,
        "exclude_topics": list(exclusions),
        "loopback_url": instance.url,
    }


def _search_with_mcp(
    instance: _MemlabInstance,
    query: KnowledgeQuery,
    exclusions: Sequence[str],
    timeout: float,
    clock: Clock,
    cold_started_at: str | None,
    cold_started: float | None,
    measure_cold_start: bool,
) -> tuple[list[RecallHit], float, dict[str, object] | None]:
    """Issue one bounded knowledge search and convert its hits to eval rows."""
    from pokemon_agent.mcpclient import McpClient, MemlabMcpTool, MemlabTool, mcp_endpoint
    from pokemon_agent.schemas.harness.communication import (
        FromHarnessToMemlabToolKnowledgeSearchReq,
    )

    client = McpClient(
        mcp_endpoint(instance.url),
        request_timeout=timeout,
        headers={"Authorization": f"Bearer {instance.token}"},
    )
    client.start()
    try:
        tool = MemlabTool(MemlabMcpTool(client))
        request = FromHarnessToMemlabToolKnowledgeSearchReq(
            query=query.query_text,
            limit=TOP_K,
            exclude_topics=frozenset(exclusions),
        )
        started = clock()
        response = tool.knowledge_search(request)
        latency_ms = (clock() - started) * 1000
        hits = [
            RecallHit(atom_uuid=hit.atom_uuid, content=hit.text, score=hit.score)
            for hit in response.hits
        ]
        cold_evidence = _cold_start_evidence(
            query, cold_started_at, cold_started, clock, measure_cold_start
        )
        return hits, latency_ms, cold_evidence
    finally:
        client.stop()


def _cold_start_evidence(
    query: KnowledgeQuery,
    started_at: str | None,
    started: float | None,
    clock: Clock,
    enabled: bool,
) -> dict[str, object] | None:
    """Record the first instance startup interval using the established boundaries."""
    if not enabled or started_at is None or started is None:
        return None
    return {
        "query_id": query.query_id,
        "sample_ref": query.sample_ref.model_dump(),
        "started_at_utc": started_at,
        "first_search_response_at_utc": datetime.now(UTC).isoformat(),
        "elapsed_ms": round((clock() - started) * 1000, 3),
        "start_event": "immediately before entering memlab_instance",
        "end_event": "immediately after the first knowledge_search response",
        "includes": [
            "instance configuration and process startup",
            "Meilisearch and memlab readiness",
            "knowledge import and local embedding/indexing",
            "MCP connection and first search",
        ],
        "excludes": ["process shutdown and temporary directory cleanup"],
    }
