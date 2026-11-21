"""memory server：MCP 注册表暴露 `recall`、`memorize`、`index`、`run_exists`、`expand` 五个工具。

tool 函数体是薄壳：信封组装（`common.envelope`）+ 委托 `memory.recall.MemoryCapability`
（分族分流、融合排序、kind 判别落族的**唯一实现**，进程内模式与 server 模式共用）。

起跑（用户本机，0924 口径）：

    python -m pokemon_agent.mcp_servers.memory_server [--config 覆盖文件.json ...]

动态记忆使用本地存储；静态知识由 Meilisearch 检索并从 Markdown 读取正文。
落盘根、检索配置与监听地址来自 `paths.memory`、`memory.*` 和
`services.memory_server_url`，Meilisearch 密钥来自配置指定的环境变量。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar
from urllib.parse import urlsplit

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import JSONResponse

from pokemon_agent.mcp_servers.common import (
    HEALTH_PATH,
    MCP_PATH,
    envelope,
    fail,
    health_payload,
)
from pokemon_agent.mcp_servers.eval_memory import EvalMemoryControl, SharedEmbedding, SharedReranker
from pokemon_agent.mcp_servers.eval_spaces import EvalSpaces
from pokemon_agent.memory import (
    HuggingFaceEmbedder,
    KnowledgeIndexSettings,
    MeilisearchClient,
    MeilisearchKnowledgeStore,
)
from pokemon_agent.memory.recall import MemoryCapability
from pokemon_agent.settings import load_config, resolve_path

mcp = FastMCP("pokemon-memory")

SERVICE_NAME = "pokemon-memory"
"""健康检查里报的服务名——探活时"连的是不是 memory server"一眼可辨。"""

_capability: MemoryCapability | None = None
_lock = threading.Lock()
_eval_control: EvalMemoryControl | None = None
T = TypeVar("T")


def start(capability: MemoryCapability) -> None:
    """注入能力实现（构造期一次）。tool 函数体全部经它委托。"""
    global _capability
    _capability = capability


def _cap() -> MemoryCapability:
    assert _capability is not None, (
        "memory server capability not injected — call start() before serving"
    )
    return _capability


def _call(operation: Callable[[MemoryCapability], T]) -> T:
    """在生产库或请求凭据指定的评测空间执行操作。"""
    if _eval_control is None:
        return operation(_cap())
    request = mcp.get_context().request_context.request
    token = request.headers.get("x-eval-space", "") if request is not None else ""
    return _eval_control.spaces.call(token, operation)


@mcp.tool()
def recall(
    query: str,
    limit: int | None,
) -> dict[str, Any]:
    """通过 Meilisearch 混合检索静态知识并返回相关性分数；limit 为 null 时不截断。"""
    assert limit is None or limit > 0, f"limit must be > 0 or None, got {limit}"
    try:
        items = _call(lambda cap: cap.recall(query=query, limit=limit))
    except AssertionError as exc:
        return fail("rejected", str(exc))
    return envelope(data={"items": items})


@mcp.tool()
def memorize(records: list[dict[str, Any]]) -> dict[str, Any]:
    """统一记忆口：把一批记忆写进记忆库，按每条的 kind 判别落族。

    records 每条：{"kind": "act"|"task"|"episode"|"run", "payload": {...}}。
    payload 形状按 kind 对应各自 schema 的 model_dump（act=ActMemory、
    task=TaskMemory、episode=EpisodeMemory、run=RunMemory）。knowledge 由
    离线导入，不经此写入口。
    返回实际落库条目（被判重跳过的不在其中）。
    """
    try:
        with _lock:
            result = _call(lambda cap: cap.memorize(records=records))
    except AssertionError as exc:
        return fail("rejected", str(exc))
    return envelope(data={"stored": list(result), "existing": result.existing})


@mcp.tool()
def index(scope: dict[str, str]) -> dict[str, Any]:
    """List direct memory children in one hierarchy scope."""
    try:
        rows = _call(lambda cap: cap.index(scope))
    except AssertionError as exc:
        return fail("rejected", str(exc))
    return envelope(data={"rows": rows})


@mcp.tool()
def run_exists(run_id: str) -> dict[str, Any]:
    """Check whether any run-owned memory record has this run id."""
    try:
        exists = _call(lambda cap: cap.run_exists(run_id))
    except AssertionError as exc:
        return fail("rejected", str(exc))
    return envelope(data={"exists": exists})


@mcp.tool()
def expand(ids: list[str]) -> dict[str, Any]:
    """Expand memory UUIDs into complete recall-shaped records."""
    items, missing = _call(lambda cap: cap.expand(ids))
    return envelope(data={"items": items, "missing": missing})


@mcp.custom_route(HEALTH_PATH, methods=["GET"])
async def health(_request: Request) -> JSONResponse:
    """健康检查（**普通 HTTP，不是 MCP tool**）：探活与运维用。

    200 且 `ready=true` 才是"可用"；能力没注入时 `ready=false`——探活端
    （`mcpclient.assert_mcp_server_ready`）据此把半启动状态挡在 run 之前。
    """
    capability = _capability
    payload = health_payload(
        SERVICE_NAME,
        ready=capability is not None or _eval_control is not None,
        root=str(capability.root) if capability is not None and _eval_control is None else None,
        transport=MCP_PATH,
    )
    if _eval_control is not None:
        payload.update(eval_spaces_version=1, fingerprint=_eval_control.fingerprint)
    return JSONResponse(payload)


@mcp.custom_route("/eval/spaces", methods=["POST"])
async def create_eval_space(request: Request) -> JSONResponse:
    if _eval_control is None:
        return JSONResponse({"error": "disabled"}, status_code=404)
    return await _eval_control.create(request)


@mcp.custom_route("/eval/spaces", methods=["DELETE"])
async def close_eval_space(request: Request) -> JSONResponse:
    if _eval_control is None:
        return JSONResponse({"error": "disabled"}, status_code=404)
    return await _eval_control.close(request)


def _listen_address(url: str | None, host: str | None, port: int | None) -> tuple[str, int]:
    """监听地址：命令行覆盖 > 配置里的服务地址 > 本机 8766。"""
    parsed = urlsplit(url) if url else None
    resolved_host = host or (parsed.hostname if parsed and parsed.hostname else "127.0.0.1")
    resolved_port = port or (parsed.port if parsed and parsed.port else 8766)
    return resolved_host, resolved_port


def main() -> None:
    """命令行入口：解析参数 → 构造能力 → 起 Streamable HTTP 服务。"""
    global _eval_control
    parser = argparse.ArgumentParser(description="pokemon memory MCP server")
    parser.add_argument(
        "--config",
        action="append",
        type=Path,
        help="覆盖全局 config.json 的运行时配置，可重复，后者胜",
    )
    parser.add_argument("--host", default=None, help="覆盖配置里 memory_server_url 的主机")
    parser.add_argument(
        "--port", type=int, default=None, help="覆盖配置里 memory_server_url 的端口"
    )
    parser.add_argument("--eval-spaces", action="store_true")
    args = parser.parse_args()

    from pokemon_agent.memory import LocalEmbeddingProvider, LocalRerankerProvider

    app = load_config(args.config).config
    host, port = _listen_address(app.services.memory_server_url, args.host, args.port)
    embedding = SharedEmbedding(LocalEmbeddingProvider(app.memory.embedding_model))
    reranker = SharedReranker(LocalRerankerProvider(app.memory.reranker_model))

    def make_capability(root: Path) -> MemoryCapability:
        memory = app.memory
        backend = memory.meilisearch
        api_key = os.environ.get(backend.api_key_env, "").strip()
        if not api_key:
            raise ValueError(f"Meilisearch requires environment variable {backend.api_key_env}")
        knowledge_store = MeilisearchKnowledgeStore(
            root / "knowledge_memory",
            MeilisearchClient(backend.url, api_key, backend.request_timeout_s),
            KnowledgeIndexSettings(
                embedders={"default": HuggingFaceEmbedder(**memory.embedder.model_dump())}
            ),
            index_prefix=backend.index_prefix,
            sync_timeout_s=backend.sync_timeout_s,
            semantic_ratio=memory.semantic_ratio,
            ranking_score_threshold=memory.ranking_score_threshold,
        )
        return MemoryCapability(
            embedding_provider=embedding,
            reranker_provider=reranker,
            memory_root=root,
            knowledge_store=knowledge_store,
            rrf_k=app.memory.rrf_k,
            fuse_multiplier=app.memory.fuse_multiplier,
            fuse_floor=app.memory.fuse_floor,
        )

    if args.eval_spaces:
        secret = os.environ.get("POKEMON_EVAL_CONTROL_SECRET", "")
        if len(secret) < 32:
            raise ValueError("eval spaces require a control secret")
        fingerprint = hashlib.sha256(
            json.dumps(app.memory.model_dump(), sort_keys=True).encode()
        ).hexdigest()
        _eval_control = EvalMemoryControl(
            EvalSpaces(resolve_path(app.paths, "memory"), make_capability), secret, fingerprint
        )
    else:
        start(make_capability(resolve_path(app.paths, "memory")))
    mcp.settings.host = host
    mcp.settings.port = port
    assert mcp.settings.streamable_http_path == MCP_PATH, (
        f"FastMCP 的 streamable 路径变了（{mcp.settings.streamable_http_path} != {MCP_PATH}）"
        "——探活地址与挂载路径是两处常量，这里对不上就说明有一处没同步"
    )
    print(f"{SERVICE_NAME} listening on http://{host}:{port}{MCP_PATH}")
    print(f"health: http://{host}:{port}{HEALTH_PATH}")
    mcp.run(transport="streamable-http")


if __name__ == "__main__":
    main()
