"""一个真实 MCP 服务承载互不相见的评测空间。"""

from __future__ import annotations

import asyncio
import subprocess
import threading
from contextlib import ExitStack, contextmanager

import pytest

from evals.agent_goal_run.solver.record import RunOneRequest
from evals.agent_goal_run.solver.run_process import _run_worker
from evals.common.shared_memory import SECRET_ENV, URL_ENV, eval_memory_space, shared_memory_service
from pokemon_agent.mcpclient.client import McpClient, McpToolError, mcp_endpoint
from pokemon_agent.settings import load_config


def test_shared_service_isolates_writes_and_rejects_missing_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MCP_MEMORY_SERVER_URL", raising=False)
    key_env = load_config().config.memory.meilisearch.api_key_env
    monkeypatch.setenv(key_env, "test-only-placeholder")
    payload = {
        "run_id": "same-run",
        "campaign_id": "default",
        "run_goal": "goal",
        "episodes": 0,
        "succeeded": 0,
        "acts_used": 0,
        "termination": "",
        "reason": "",
        "summary_source": "fallback_empty",
        "summary": "",
        "quality_score": 0.0,
        "quality_rationale": "",
        "pointers": [],
        "index": {},
    }
    with shared_memory_service() as (url, secret), ExitStack() as stack:
        monkeypatch.setenv(URL_ENV, url)
        monkeypatch.setenv(SECRET_ENV, secret)
        spaces = [stack.enter_context(eval_memory_space({})) for _ in range(3)]
        clients = [
            McpClient(
                mcp_endpoint(url),
                request_timeout=300.0,
                headers={"x-eval-space": space["memory_space"]},
            )
            for space in spaces
        ]
        unauthorized = McpClient(mcp_endpoint(url), request_timeout=300.0)
        for client in [*clients, unauthorized]:
            client.start()
            stack.callback(client.stop)

        first = clients[0].call_tool_sync(
            "memorize", {"records": [{"kind": "run", "payload": payload}]}
        )
        assert first["ok"] and len(first["data"]["stored"]) == 1
        record_id = first["data"]["stored"][0]["uuid"]
        other = clients[1].call_tool_sync("expand", {"ids": [record_id]})
        assert other["data"]["missing"] == [record_id]
        second = clients[1].call_tool_sync(
            "memorize", {"records": [{"kind": "run", "payload": payload}]}
        )
        assert second["ok"] and len(second["data"]["stored"]) == 1
        third = clients[2].call_tool_sync("expand", {"ids": [record_id]})
        assert third["data"]["missing"] == [record_id]
        with pytest.raises(McpToolError):
            unauthorized.call_tool_sync("expand", {"ids": [record_id]})


def test_cancellation_waits_for_worker_before_releasing_its_space(monkeypatch, tmp_path) -> None:
    entered = threading.Event()
    finish = threading.Event()
    closed = threading.Event()

    @contextmanager
    def services(_options):
        try:
            yield {"memory_space": "test-space", "memlab_server_url": "http://fake-memlab"}
        finally:
            closed.set()

    def run(*args, **kwargs):
        entered.set()
        assert finish.wait(5)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr("evals.agent_goal_run.solver.run_process._worker_services", services)
    monkeypatch.setattr(subprocess, "run", run)
    run_config_path = tmp_path / "config.json"
    run_config_path.write_text("{}", encoding="utf-8")
    request = RunOneRequest(
        work_dir=str(tmp_path),
        run_config_path=str(run_config_path),
        sample_id="sample",
        models={},
        trace_backend="local",
        version="test",
    )

    async def exercise():
        task = asyncio.create_task(_run_worker(request, 10, {}))
        assert await asyncio.to_thread(entered.wait, 5)
        task.cancel()
        await asyncio.sleep(0.05)
        assert not closed.is_set()
        finish.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert closed.is_set()

    asyncio.run(exercise())
