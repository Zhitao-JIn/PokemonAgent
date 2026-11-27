"""MCP client session 管理：连接 server、注册表缓存、call 转发、异常翻译。

**同步外观、异步内核**：MCP SDK 的 client 是 async 的，而 harness 全同步——
本模块在后台线程持一个事件循环，`call_tool_sync` 经
`asyncio.run_coroutine_threadsafe` 同步等待，调用方（MemlabTool / 图节点）
看不到任何 async。

**连接策略**：后台事件循环中的单一任务持有 streamable HTTP transport 与
`ClientSession`；所有 MCP 调用复用会话。失败调用不重放，下次调用按需重建会话。

**异常翻译**：JSON-RPC error（方法不存在、transport 断）→ `McpTransportError`；
工具执行失败（isError=true）→ `McpToolError`（带工具返回的文本）——与进程内
实现的异常语义对齐（调用方 except 的东西是稳定的）。

**地址形状**：env / 装配只给 **base**（`http://127.0.0.1:8766`）——MCP 端点与
健康检查的路径是本文件的协议常量，不在配置里重复第二遍（重复就会出现
"改了端口忘了改 health 路径"那种漂移）。

**build 前探活**：`assert_mcp_server_ready()` 打 `/health`，服务不在场或能力
没注入就地抛错——与 Langfuse（`trace/langfuse_support.py::assert_server_ready`）
同款先例：把"服务没起"挡在 run 开始之前，而不是跑一半才发现账/记忆静默丢。
"""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import AsyncIterator
from concurrent.futures import TimeoutError as FutureTimeoutError
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mcp import ClientSession

MCP_PATH = "/mcp"
"""MCP Streamable HTTP 的挂载路径（server 侧由 FastMCP 默认，见 `mcp_servers/`）。"""

HEALTH_PATH = "/health"
"""健康检查路径：**不是 MCP tool**——它是普通 HTTP 路由，不进 `tools/list`，
因此不会混进"能力面"（模型可见的工具清单）里。"""


def mcp_endpoint(base_url: str) -> str:
    """base（`http://host:port`）→ MCP 端点（`http://host:port/mcp`）。"""
    return f"{base_url.rstrip('/')}{MCP_PATH}"


def health_url(base_url: str) -> str:
    """base → 健康检查地址（`http://host:port/health`）。"""
    return f"{base_url.rstrip('/')}{HEALTH_PATH}"


def assert_mcp_server_ready(
    base_url: str,
    service: str = "mcp",
    *,
    timeout: float = 5.0,
    require_ready: bool = True,
) -> dict[str, Any]:
    """启动前探针：MCP server 必须可达、且能力已注入，否则抛 `McpTransportError`。

    `service` 只进报错文案（"memory / world 哪个没起"要一眼看出来）。
    返回 health 载荷（含 `version` / `ready` 等），供调用方打进日志。

    前置条件：`base_url` 非空（空 = 没配，装配点应当直接按"进程内模式"走，
    不该调到这里）。
    后置条件：`/health` 返回 200、`status == "ok"`、且 `ready` 为真——
    require_ready=False 用于以 HTTP 200 和 status 表示就绪的服务。
    """
    assert base_url.strip(), "assert_mcp_server_ready needs a non-empty base URL"
    import httpx

    url = health_url(base_url)
    try:
        response = httpx.get(url, timeout=timeout, follow_redirects=True, trust_env=False)
    except httpx.HTTPError as error:
        raise McpTransportError(
            f"{service} MCP server 不可达（{url}）——run 开始前先把它起起来：{error}"
        ) from error
    if response.status_code != 200:
        raise McpTransportError(
            f"{service} MCP server 健康检查非 200（{url} → {response.status_code}）"
        )
    payload = response.json()
    if payload.get("status") != "ok":
        raise McpTransportError(f"{service} MCP server 健康检查未通过：{payload}")
    if require_ready and not payload.get("ready"):
        raise McpTransportError(
            f"{service} MCP server 起了但能力没注入（{url} → ready=false）——"
            "server 进程没走到 start()，属于半启动状态"
        )
    return payload


class McpTransportError(RuntimeError):
    """transport/协议级失败：连不上、方法不存在、响应非法。"""


class McpToolError(RuntimeError):
    """工具执行失败（isError=true），或门面收到必须成功操作的失败信封。"""


class McpCallTimeout(McpTransportError):
    """本地等待 MCP tool 结果超时；当前会话已丢弃，原请求不会重放。"""


@dataclass
class _ToolCall:
    """后台会话任务待执行的一次调用。"""

    name: str
    arguments: dict[str, Any]
    preserve_result: bool
    response: asyncio.Future[dict[str, Any]]


class McpClient:
    """对一个 MCP server 的同步客户端外观。

    一个后台任务持有长连接与 `ClientSession`，连续调用复用该会话。transport 断开或
    请求超时后丢弃会话，下一次调用重建；失败的 tool 调用不自动重试。请求超时只取消
    客户端等待并关闭本地会话，服务端已开始运行的脚本不会因此停止，返回后世界可能仍在变化。

    用法：
        client = McpClient("http://127.0.0.1:8766/mcp", request_timeout=300.0)
        client.start()
        result = client.call_tool_sync("recall", {"query": "...", "limit": 8})
        client.stop()
    """

    def __init__(
        self,
        server_url: str,
        request_timeout: float,
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        assert request_timeout > 0, "request_timeout must be positive"
        self._url = server_url
        self._timeout = request_timeout
        self._headers = dict(headers) if headers else None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._registry: list[str] | None = None
        self._requests: asyncio.Queue[_ToolCall | None] | None = None
        self._session_task: asyncio.Task[None] | None = None
        self._call_lock = threading.Lock()

    # ---- 生命周期 ----

    def start(self) -> None:
        """起后台事件循环线程（幂等）。"""
        if self._thread is not None and self._thread.is_alive():
            return
        self._ready.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="mcpclient")
        self._thread.start()
        if not self._ready.wait(timeout=10.0):
            raise McpTransportError("MCP client event loop did not start")
        assert self._loop is not None, "mcpclient event loop failed to start"

    def stop(self) -> None:
        """关闭长连接并停止事件循环（幂等）。"""
        with self._call_lock:
            loop = self._loop
            if loop is None or not loop.is_running():
                return
            asyncio.run_coroutine_threadsafe(self._close_session(), loop).result()
            loop.call_soon_threadsafe(loop.stop)
            if self._thread is not None:
                self._thread.join()
            self._loop = None
            self._thread = None
            self._requests = None
            self._session_task = None

    def _run_loop(self) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        self._requests = asyncio.Queue()
        self._ready.set()
        loop.run_forever()
        pending = asyncio.all_tasks(loop)
        for task in pending:
            task.cancel()
        if pending:
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
        loop.close()

    # ---- 注册表 ----

    @property
    def registry(self) -> list[str]:
        """tools/list 缓存的能力名清单（首次访问时拉取）。"""
        if self._registry is None:
            result = self.call_tool_sync("__list_tools__", {})
            self._registry = list(result["tools"])
        return self._registry

    # ---- 调用 ----

    def call_tool_sync(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """同步调用 server 的一个 tool，返回信封 dict。

        `__list_tools__` 是内部约定：返回注册表名清单而非信封。
        """
        return self._call_sync(name, arguments, preserve_result=False)

    def call_tool_result_sync(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """调用 tool 并保留标准 `CallToolResult` 外层，不解包内容或错误结果。"""
        return self._call_sync(name, arguments, preserve_result=True)

    def _call_sync(
        self, name: str, arguments: dict[str, Any], *, preserve_result: bool
    ) -> dict[str, Any]:
        """序列化同步调用，并在本地等待超时时取消请求、丢弃会话。"""
        with self._call_lock:
            loop = self._loop
            assert loop is not None and loop.is_running(), "call start() before calling an MCP tool"
            future = asyncio.run_coroutine_threadsafe(
                self._submit_call(name, arguments, preserve_result=preserve_result), loop
            )
            try:
                return future.result(timeout=self._timeout)
            except FutureTimeoutError as error:
                if future.done():
                    return future.result()
                future.cancel()
                self._discard_session_sync(loop)
                raise McpCallTimeout(
                    f"MCP tool {name!r} exceeded request timeout {self._timeout:g}s"
                ) from error

    async def _submit_call(
        self, name: str, arguments: dict[str, Any], *, preserve_result: bool
    ) -> dict[str, Any]:
        """交由唯一会话任务执行一次调用并等待它的结果。"""
        requests = self._requests
        assert requests is not None, "MCP client event loop has no request queue"
        response = asyncio.get_running_loop().create_future()
        request = _ToolCall(name, arguments, preserve_result, response)
        await requests.put(request)
        task = self._session_task
        if task is None or task.done():
            task = asyncio.create_task(self._session_worker(), name="mcpclient-session")
            self._session_task = task
        try:
            return await response
        except asyncio.CancelledError:
            response.cancel()
            raise
        except McpTransportError:
            await asyncio.gather(task, return_exceptions=True)
            if self._session_task is task:
                self._session_task = None
            raise

    async def _next_pending_call(
        self, requests: asyncio.Queue[_ToolCall | None]
    ) -> _ToolCall | None:
        """取下一条待执行的请求：跳过 response 已完成的，遇关闭哨兵返回 None。"""
        while True:
            request = await requests.get()
            if request is None:
                return None
            if not request.response.done():
                return request

    async def _session_worker(self) -> None:
        """持有 transport 与 session，依序处理请求直到关闭或传输失败。"""
        requests = self._requests
        assert requests is not None, "MCP client event loop has no request queue"
        request = await self._next_pending_call(requests)
        if request is None:
            return
        try:
            async with self._session_context() as session:
                await session.initialize()
                while request is not None:
                    try:
                        result = await self._call_session(
                            session, request.name, request.arguments, request.preserve_result
                        )
                    except McpToolError as error:
                        if not request.response.done():
                            request.response.set_exception(error)
                    else:
                        if not request.response.done():
                            request.response.set_result(result)
                    request = await self._next_pending_call(requests)
        except asyncio.CancelledError:
            if request is not None and not request.response.done():
                request.response.set_exception(McpTransportError("MCP session was discarded"))
            raise
        except Exception as error:
            tool_name = request.name if request is not None else "<session>"
            transport_error = (
                error
                if isinstance(error, McpTransportError)
                else McpTransportError(f"MCP tool {tool_name!r} transport failed: {error}")
            )
            if request is not None and not request.response.done():
                request.response.set_exception(transport_error)
            raise transport_error from error
        finally:
            if self._session_task is asyncio.current_task():
                self._session_task = None

    @asynccontextmanager
    async def _session_context(self) -> AsyncIterator[ClientSession]:
        """打开一个 MCP session；测试夹具可替换传输上下文。"""
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client

        async with (
            streamablehttp_client(self._url, headers=self._headers) as (
                read,
                write,
                _get_session_id,
            ),
            ClientSession(read, write) as session,
        ):
            yield session

    async def _call_session(
        self,
        session: ClientSession,
        name: str,
        arguments: dict[str, Any],
        preserve_result: bool,
    ) -> dict[str, Any]:
        """调用持久 session，并保持两种公开返回形状。"""
        if name == "__list_tools__":
            tools = await session.list_tools()
            return {"tools": [tool.name for tool in tools.tools]}
        result = await session.call_tool(name, arguments)
        if preserve_result:
            return result.model_dump(mode="json", by_alias=True, exclude_none=True)
        if result.isError:
            text = result.content[0].text if result.content else "tool error"
            raise McpToolError(text)
        if result.structuredContent is not None:
            return dict(result.structuredContent)
        if result.content and result.content[0].text:
            return dict(json.loads(result.content[0].text))
        raise McpTransportError("tool returned empty content")

    def _discard_session_sync(self, loop: asyncio.AbstractEventLoop) -> None:
        """等待后台任务退出 transport context，确保超时会话不泄漏到后续调用。"""
        asyncio.run_coroutine_threadsafe(self._discard_session(), loop).result()

    async def _discard_session(self) -> None:
        """取消当前会话任务并等待其退出，再清空队列里残留的请求。"""
        task = self._session_task
        if task is not None:
            self._session_task = None
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        requests = self._requests
        assert requests is not None, "MCP client event loop has no request queue"
        while True:
            try:
                request = requests.get_nowait()
            except asyncio.QueueEmpty:
                break
            if request is not None and not request.response.done():
                request.response.set_exception(McpTransportError("MCP session was discarded"))

    async def _close_session(self) -> None:
        """正常关闭空闲会话任务。"""
        task = self._session_task
        requests = self._requests
        if task is None:
            return
        if requests is not None and not task.done():
            await requests.put(None)
        await asyncio.gather(task, return_exceptions=True)
        if self._session_task is task:
            self._session_task = None
