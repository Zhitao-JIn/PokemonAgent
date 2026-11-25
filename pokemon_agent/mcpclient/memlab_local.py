"""Harness 记忆信封与 memlab 三项远端能力之间的转换。"""

import os
from threading import Lock

from pokemon_agent.schemas.harness.communication import (
    FromHarnessToMemlabToolIngestReq,
    FromHarnessToMemlabToolIngestResp,
    FromHarnessToMemlabToolRetrieveReq,
    FromHarnessToMemlabToolRetrieveResp,
    FromHarnessToMemlabToolUnitsNoteReq,
    FromHarnessToMemlabToolUnitsNoteResp,
)

from .client import McpClient, McpTransportError, assert_mcp_server_ready, mcp_endpoint
from .memlab_events import act_to_event
from .memlab_notes import parse_unit_note, render_unit_note, unit_scope
from .memlab_tool import MemlabMcpTool, MemlabOperations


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
