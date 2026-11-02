"""评测空间的控制面和共享模型同步。"""

from __future__ import annotations

import base64
import binascii
import hmac
import json
import threading
from typing import Any

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse

from pokemon_agent.mcp_servers.eval_spaces import EvalSpaces
from pokemon_agent.memory.embedding_provider import EmbeddingProviderPort
from pokemon_agent.memory.reranker_provider import RerankerProviderPort


class SharedEmbedding:
    """串行共享向量模型及其惰性加载。"""

    def __init__(self, provider: EmbeddingProviderPort) -> None:
        self._provider = provider
        self._lock = threading.Lock()

    def embed(self, texts: list[str]) -> list[list[float]]:
        with self._lock:
            return self._provider.embed(texts)


class SharedReranker:
    """串行共享重排模型及其惰性加载。"""

    def __init__(self, provider: RerankerProviderPort) -> None:
        self._provider = provider
        self._lock = threading.Lock()

    def rerank(self, query: str, documents: list[str]) -> list[float]:
        with self._lock:
            return self._provider.rerank(query, documents)


class EvalMemoryControl:
    """只允许持有控制凭据的评测创建和释放自己的空间。"""

    def __init__(self, spaces: EvalSpaces, secret: str, fingerprint: str) -> None:
        self.spaces = spaces
        self.secret = secret
        self.fingerprint = fingerprint

    async def create(self, request: Request) -> JSONResponse:
        """接收受限的种子文件并初始化空间。"""
        if not hmac.compare_digest(request.headers.get("x-eval-control", ""), self.secret):
            return JSONResponse({"error": "unauthorized"}, status_code=403)
        try:
            body = bytearray()
            async for chunk in request.stream():
                body.extend(chunk)
                if len(body) > 48 * 1024 * 1024:
                    return JSONResponse({"error": "seed too large"}, status_code=413)
            payload: Any = json.loads(body)
            files = payload["files"]
            if not isinstance(files, dict) or len(files) > 10000:
                raise ValueError("invalid files")
            decoded = {name: base64.b64decode(data, validate=True) for name, data in files.items()}
            token = await run_in_threadpool(self.spaces.create, decoded)
        except (KeyError, TypeError, ValueError, binascii.Error):
            return JSONResponse({"error": "invalid seed"}, status_code=400)
        return JSONResponse({"token": token})

    async def close(self, request: Request) -> JSONResponse:
        """只凭空间自身凭据释放空间。"""
        token = request.headers.get("x-eval-space", "")
        try:
            await run_in_threadpool(self.spaces.close, token)
        except KeyError:
            return JSONResponse({"error": "unknown space"}, status_code=404)
        return JSONResponse({"closed": True})
