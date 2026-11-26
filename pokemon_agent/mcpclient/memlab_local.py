"""Harness 记忆与知识信封和 memlab 原生字段之间的转换。"""

import logging
import os
import re
from threading import Lock

from pokemon_agent.knowledge.atom_format import strip_search_header
from pokemon_agent.schemas.harness.communication import (
    FromHarnessToMemlabToolIngestReq,
    FromHarnessToMemlabToolIngestResp,
    FromHarnessToMemlabToolKnowledgeSearchReq,
    FromHarnessToMemlabToolKnowledgeSearchResp,
    FromHarnessToMemlabToolRetrieveReq,
    FromHarnessToMemlabToolRetrieveResp,
    FromHarnessToMemlabToolUnitsNoteReq,
    FromHarnessToMemlabToolUnitsNoteResp,
    KnowledgeHit,
)

from .client import McpClient, McpTransportError, assert_mcp_server_ready, mcp_endpoint
from .memlab_events import act_to_event
from .memlab_notes import parse_unit_note, render_unit_note, unit_scope
from .memlab_tool import KnowledgeChunkHit, MemlabMcpTool, MemlabOperations

_LOGGER = logging.getLogger(__name__)
_ATOM_SOURCE_PATH = re.compile(r"([0-9a-f]{32})\.md")


class MemlabTool:
    @classmethod
    def build(cls, *, server_url: str, token_env: str, request_timeout: float) -> "MemlabTool":
        """检查 v3 服务并用指定环境变量中的凭据打开 MCP 会话。"""
        token = os.getenv(token_env)
        if not token:
            raise McpTransportError(f"memlab requires a token from {token_env}")
        assert_mcp_server_ready(server_url, "memlab", require_ready=False)
        client = McpClient(
            mcp_endpoint(server_url), request_timeout, headers={"Authorization": f"Bearer {token}"}
        )
        client.start()
        return cls(MemlabMcpTool(client))

    def __init__(self, remote: MemlabOperations) -> None:
        self._remote = remote
        self._steps: dict[tuple[str, str], int] = {}
        self._last_time: dict[tuple[str, str], str] = {}
        self._pending_time: dict[str, str] = {}
        self._lock = Lock()

    def ingest(self, req: FromHarnessToMemlabToolIngestReq) -> FromHarnessToMemlabToolIngestResp:
        """写入整批动作；回退步号属于调用方违约，拒收项不推进步号。"""
        with self._lock:
            steps = self._steps.copy()
            times = self._last_time.copy()
            events = []
            for act in req.acts:
                key = (act.run_id, act.episode_id)
                previous = steps.get(key, -1)
                assert act.step >= previous, f"step {act.step} precedes {previous} in {key}"
                event = act_to_event(act, req.campaign_id)
                timestamp = self._pending_time.get(event.id)
                if act.step == previous:
                    timestamp = times[key]
                if timestamp is not None:
                    event.occurred_at = timestamp
                events.append(event)
                steps[key], times[key] = act.step, event.occurred_at
            self._pending_time.update({e.id: e.occurred_at for e in events})
            result = self._remote.events_ingest(events)
            rejected = {r.id for r in result.rejected}
            for act, event in zip(req.acts, events, strict=True):
                self._pending_time.pop(event.id, None)
                if event.id not in rejected:
                    key = (act.run_id, act.episode_id)
                    self._steps[key], self._last_time[key] = act.step, event.occurred_at
            return FromHarnessToMemlabToolIngestResp.model_validate(result.model_dump())

    def units_note(
        self, req: FromHarnessToMemlabToolUnitsNoteReq
    ) -> FromHarnessToMemlabToolUnitsNoteResp:
        description, stamp, body = render_unit_note(req.memory)
        result = self._remote.units_note(
            unit_scope(req.memory, req.campaign_id), description, body, stamp
        )
        return FromHarnessToMemlabToolUnitsNoteResp(commit=result.commit)

    def retrieve(
        self, req: FromHarnessToMemlabToolRetrieveReq
    ) -> FromHarnessToMemlabToolRetrieveResp:
        result = self._remote.agent_retrieve(req.task, req.instructions)
        errors = [result.error] if result.error else []
        notes = []
        for note in result.notes:
            memory = None
            if note.scope:
                try:
                    memory = parse_unit_note(note.text, note.scope)
                except ValueError as error:
                    errors.append(f"{note.id}: {error}")
            notes.append({**note.model_dump(), "memory": memory})
        return FromHarnessToMemlabToolRetrieveResp(
            commit=result.commit,
            notes=notes,
            reason=result.reason,
            usage=result.usage,
            error="\n".join(errors) if errors else result.error,
        )

    def knowledge_import(self, source_dir: str) -> int:
        """导入服务端本地知识目录并返回块数。"""
        return self._remote.knowledge_import(source_dir)

    def knowledge_search(
        self, req: FromHarnessToMemlabToolKnowledgeSearchReq
    ) -> FromHarnessToMemlabToolKnowledgeSearchResp:
        """返回按分数排序的过滤结果；检索不可用和传输错误原样抛出。"""
        assert req.limit > 0, "knowledge_search requires a positive limit"
        chunks = self._remote.knowledge_search(req.query, req.limit + max(req.limit, 10))
        distinct: dict[str, KnowledgeHit] = {}
        for chunk in sorted(chunks, key=lambda chunk: chunk.score, reverse=True):
            hit = _knowledge_hit(chunk)
            if hit is not None and hit.topic not in req.exclude_topics:
                distinct.setdefault(hit.atom_uuid, hit)

        hits = list(distinct.values())[: req.limit]
        assert len(hits) <= req.limit
        assert all(hit.topic not in req.exclude_topics for hit in hits)
        assert len({hit.atom_uuid for hit in hits}) == len(hits)
        return FromHarnessToMemlabToolKnowledgeSearchResp(hits=hits)


def _knowledge_hit(chunk: KnowledgeChunkHit) -> KnowledgeHit | None:
    """丢弃并记录无法转换成原子的知识块。"""
    match = _ATOM_SOURCE_PATH.fullmatch(chunk.source_path)
    if match is None:
        _LOGGER.warning("Discarding knowledge hit with invalid source_path: %r", chunk.source_path)
        return None
    try:
        header, body = strip_search_header(chunk.text)
    except ValueError as error:
        _LOGGER.warning("Discarding malformed knowledge hit %r: %s", chunk.source_path, error)
        return None

    return KnowledgeHit(
        atom_uuid=match[1],
        topic=header.topic,
        title=header.title,
        text=f"## {header.title}\n{body}".strip(),
        score=chunk.score,
    )
