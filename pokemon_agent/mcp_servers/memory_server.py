"""通过 MCP 提供静态知识召回。"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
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
from pokemon_agent.mcp_servers.eval_memory import EvalMemoryControl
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


    app = load_config(args.config).config
    host, port = _listen_address(app.services.memory_server_url, args.host, args.port)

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
        return MemoryCapability(knowledge_store=knowledge_store)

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
