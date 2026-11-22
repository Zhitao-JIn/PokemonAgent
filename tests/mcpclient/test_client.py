"""MCP 客户端复用、超时取消与断连恢复的本机 HTTP 用法。"""

from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
from collections.abc import Iterator

import pytest
import uvicorn
from mcp.server.fastmcp import FastMCP
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from pokemon_agent.mcpclient import McpCallTimeout, McpClient, McpTransportError, mcp_endpoint
from pokemon_agent.mcpclient.client import _ToolCall


class _RequestProbe:
    """记录 MCP 初始化与 tool 请求，并可让一次请求遇到本机 503。"""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app
        self.initialize_count = 0
        self.tool_requests: list[str] = []
        self.fail_next_tool_call = False
        self._lock = threading.Lock()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] != "/mcp" or scope["method"] != "POST":
            await self._app(scope, receive, send)
            return
        body = await self._read_body(receive)
        messages = json.loads(body)
        if isinstance(messages, dict):
            messages = [messages]
        should_fail = False
        for message in messages:
            method = message.get("method")
            if method == "initialize":
                with self._lock:
                    self.initialize_count += 1
            if method == "tools/call":
                name = message["params"]["name"]
                with self._lock:
                    self.tool_requests.append(name)
                    should_fail = self.fail_next_tool_call
                    self.fail_next_tool_call = False
        if should_fail:
            await self._send_unavailable(send)
            return
        await self._forward(body, scope, receive, send)

    @staticmethod
    async def _read_body(receive: Receive) -> bytes:
        chunks: list[bytes] = []
        while True:
            message = await receive()
            if message["type"] != "http.request":
                continue
            chunks.append(message.get("body", b""))
            if not message.get("more_body", False):
                return b"".join(chunks)

    async def _forward(self, body: bytes, scope: Scope, receive: Receive, send: Send) -> None:
        delivered = False

        async def replay_receive() -> Message:
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self._app(scope, replay_receive, send)

    @staticmethod
    async def _send_unavailable(send: Send) -> None:
        await send(
            {
                "type": "http.response.start",
                "status": 503,
                "headers": [(b"content-type", b"text/plain")],
            }
        )
        await send({"type": "http.response.body", "body": b"connection interrupted"})


class _LocalMcpServer:
    """一个 loopback FastMCP 服务，提供快速与延迟工具。"""

    def __init__(self) -> None:
        self.tool_calls: list[tuple[str, str]] = []
        self.slow_started = threading.Event()
        self.slow_finished = threading.Event()
        mcp = FastMCP("mcp-client-tests")

        @mcp.tool()
        async def echo(value: str) -> dict[str, str]:
            self.tool_calls.append(("echo", value))
            return {"value": value}

        @mcp.tool()
        async def slow() -> dict[str, str]:
            self.tool_calls.append(("slow", ""))
            self.slow_started.set()
            await asyncio.sleep(1.2)
            self.slow_finished.set()
            return {"value": "finished"}

        self.probe = _RequestProbe(mcp.streamable_http_app())
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            self.port = sock.getsockname()[1]
        config = uvicorn.Config(
            self.probe,
            host="127.0.0.1",
            port=self.port,
            log_level="critical",
            access_log=False,
            timeout_graceful_shutdown=1,
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(
            target=self._server.run, daemon=True, name="mcp-test-server"
        )

    @property
    def url(self) -> str:
        """Return the loopback MCP base URL."""
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> None:
        """Start the local HTTP server and wait until its socket is serving."""
        self._thread.start()
        deadline = time.monotonic() + 10
        while not self._server.started and self._thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert self._server.started, "loopback MCP test server did not start"

    def stop(self) -> None:
        """Stop the local HTTP server with bounded graceful and forced waits."""
        self._server.should_exit = True
        self._thread.join(timeout=5)
        if self._thread.is_alive():
            self._server.force_exit = True
            self._thread.join(timeout=5)
        assert not self._thread.is_alive(), "loopback MCP test server did not stop"


@pytest.fixture
def local_mcp_server() -> Iterator[_LocalMcpServer]:
    server = _LocalMcpServer()
    server.start()
    try:
        yield server
    finally:
        server.stop()


def test_calls_reuse_one_streamable_http_session(local_mcp_server: _LocalMcpServer) -> None:
    client = McpClient(mcp_endpoint(local_mcp_server.url), request_timeout=5.0)
    client.start()
    try:
        assert {"echo", "slow"}.issubset(client.registry)
        assert client.call_tool_sync("echo", {"value": "first"}) == {"value": "first"}
        assert client.call_tool_sync("echo", {"value": "second"}) == {"value": "second"}
        preserved = client.call_tool_result_sync("echo", {"value": "outer"})

        assert preserved["isError"] is False
        assert local_mcp_server.probe.initialize_count == 1
        assert local_mcp_server.tool_calls == [
            ("echo", "first"),
            ("echo", "second"),
            ("echo", "outer"),
        ]
    finally:
        client.stop()


def test_timeout_discards_the_session_before_the_next_call(
    local_mcp_server: _LocalMcpServer,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
    ):
        monkeypatch.delenv(name, raising=False)
    client = McpClient(mcp_endpoint(local_mcp_server.url), request_timeout=0.5)
    client.start()
    try:
        assert client.call_tool_sync("echo", {"value": "before"}) == {"value": "before"}
        with pytest.raises(McpCallTimeout, match=r"slow.*0\.5s"):
            client.call_tool_sync("slow", {})

        assert local_mcp_server.slow_started.is_set()
        assert client.call_tool_sync("echo", {"value": "after"}) == {"value": "after"}
        assert local_mcp_server.probe.initialize_count == 2
        assert local_mcp_server.probe.tool_requests == ["echo", "slow", "echo"]
    finally:
        client.stop()
        local_mcp_server.slow_finished.wait(timeout=2)


def test_transport_failure_reconnects_without_replaying_the_failed_call(
    local_mcp_server: _LocalMcpServer,
) -> None:
    client = McpClient(mcp_endpoint(local_mcp_server.url), request_timeout=5.0)
    client.start()
    try:
        assert client.call_tool_sync("echo", {"value": "before"}) == {"value": "before"}
        local_mcp_server.probe.fail_next_tool_call = True
        with pytest.raises(McpTransportError):
            client.call_tool_sync("echo", {"value": "interrupted"})

        assert local_mcp_server.probe.tool_requests == ["echo", "echo"]
        assert local_mcp_server.tool_calls == [("echo", "before")]
        assert client.call_tool_sync("echo", {"value": "after"}) == {"value": "after"}
        assert local_mcp_server.probe.initialize_count == 2
        assert local_mcp_server.probe.tool_requests == ["echo", "echo", "echo"]
        assert local_mcp_server.tool_calls == [("echo", "before"), ("echo", "after")]
    finally:
        client.stop()


def test_cancelled_request_is_not_executed_by_the_next_session(
    local_mcp_server: _LocalMcpServer,
) -> None:
    """复现「取消发生在请求被取走之前」：队列里残留的已取消请求不得被新会话执行。"""
    client = McpClient(mcp_endpoint(local_mcp_server.url), request_timeout=5.0)
    client.start()
    try:

        async def inject_cancelled_call() -> None:
            response = asyncio.get_running_loop().create_future()
            response.cancel()
            requests = client._requests
            assert requests is not None
            requests.put_nowait(
                _ToolCall(
                    name="cancelled_probe",
                    arguments={"value": "discarded"},
                    preserve_result=False,
                    response=response,
                )
            )

        loop = client._loop
        assert loop is not None
        asyncio.run_coroutine_threadsafe(inject_cancelled_call(), loop).result()

        assert client.call_tool_sync("echo", {"value": "kept"}) == {"value": "kept"}
        assert "cancelled_probe" not in local_mcp_server.probe.tool_requests
        assert local_mcp_server.probe.tool_requests == ["echo"]
        assert local_mcp_server.tool_calls == [("echo", "kept")]
    finally:
        client.stop()
