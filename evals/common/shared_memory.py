"""目标评测共享 memory 服务与独立空间的生命周期。"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

import httpx

from evals.common.eval_services import (
    _copy_logs,
    _memory_config,
    _prepare_memory,
    available_port,
    start_process,
    stop_process,
    wait_ready,
)
from pokemon_agent.settings import load_config

URL_ENV = "POKEMON_EVAL_SHARED_MEMORY_URL"
SECRET_ENV = "POKEMON_EVAL_CONTROL_SECRET"
_SERVICE_CONTEXT: ContextVar[tuple[str, str] | None] = ContextVar(
    "eval_memory_service", default=None
)


@contextmanager
def bind_shared_memory(url: str, secret: str) -> Iterator[None]:
    """向本次评测的异步调用链传递服务上下文。"""
    token = _SERVICE_CONTEXT.set((url, secret))
    try:
        yield
    finally:
        _SERVICE_CONTEXT.reset(token)


def current_shared_memory() -> tuple[str, str] | None:
    """获取本调用链绑定的服务；环境值仅供显式外部接线。"""
    bound = _SERVICE_CONTEXT.get()
    if bound is not None:
        return bound
    url, secret = os.environ.get(URL_ENV), os.environ.get(SECRET_ENV)
    return (url, secret) if url and secret else None


@contextmanager
def _service_directory() -> Iterator[Path]:
    """等待 Windows 释放子进程的日志句柄，再删除服务临时目录。"""
    directory = tempfile.TemporaryDirectory(prefix="pokemon-eval-memory-")
    try:
        yield Path(directory.name)
    finally:
        for attempt in range(20):
            try:
                directory.cleanup()
                break
            except PermissionError:
                if attempt == 19:
                    raise
                time.sleep(0.5)


def _fingerprint() -> str:
    memory = load_config().config.memory.model_dump()
    return hashlib.sha256(json.dumps(memory, sort_keys=True).encode()).hexdigest()


def _check_service(url: str) -> None:
    with httpx.Client(timeout=5, trust_env=False) as client:
        response = client.get(f"{url}/health")
        response.raise_for_status()
        data = response.json()
    if (
        not data.get("ready")
        or data.get("service") != "pokemon-memory"
        or data.get("eval_spaces_version") != 1
        or data.get("fingerprint") != _fingerprint()
    ):
        raise RuntimeError("memory service is not compatible with isolated evaluation")


@contextmanager
def shared_memory_service() -> Iterator[tuple[str, str]]:
    """复用显式服务或启动一个评测专用服务；只关闭自己启动的服务。"""
    existing = os.environ.get("MCP_MEMORY_SERVER_URL", "").rstrip("/")
    if existing:
        secret = os.environ.get(SECRET_ENV, "")
        if len(secret) < 32:
            raise RuntimeError("external eval memory requires POKEMON_EVAL_CONTROL_SECRET")
        _check_service(existing)
        yield existing, secret
        return
    with _service_directory() as root:
        port = available_port()
        url = f"http://127.0.0.1:{port}"
        secret = secrets.token_urlsafe(32)
        config = _memory_config(root, port)
        env = {**os.environ, SECRET_ENV: secret, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
        log = root / "memory.log"
        process = start_process(
            [
                "-m",
                "pokemon_agent.mcp_servers.memory_server",
                "--config",
                str(config),
                "--port",
                str(port),
                "--eval-spaces",
            ],
            log,
            env,
        )
        try:
            wait_ready(process, url)
            _check_service(url)
            yield url, secret
        finally:
            try:
                stop_process(process)
            finally:
                _copy_logs([log])


@contextmanager
def eval_memory_space(options: dict[str, object]) -> Iterator[dict[str, str]]:
    """初始化一份样本空间，退出时只释放该空间。"""
    url = str(options.get("shared_memory_url") or os.environ.get(URL_ENV, ""))
    secret = str(options.get("shared_memory_secret") or os.environ.get(SECRET_ENV, ""))
    if not url or not secret:
        raise RuntimeError("shared eval memory service was not configured")
    with tempfile.TemporaryDirectory(prefix="pokemon-eval-seed-") as directory:
        root = Path(directory)
        source = options.get("knowledge_source")
        seed = options.get("memory_seed")
        excluded = set(options.get("knowledge_exclude_topics", ()))
        _prepare_memory(root, source, seed, excluded)
        files = {
            p.relative_to(root / "memory").as_posix(): base64.b64encode(p.read_bytes()).decode()
            for p in (root / "memory").rglob("*")
            if p.is_file()
        }
        with httpx.Client(timeout=120, trust_env=False) as client:
            response = client.post(
                f"{url}/eval/spaces", headers={"x-eval-control": secret}, json={"files": files}
            )
            response.raise_for_status()
            token = response.json()["token"]
            try:
                yield {"MCP_MEMORY_SERVER_URL": url, "POKEMON_EVAL_MEMORY_SPACE": token}
            finally:
                response = client.request(
                    "DELETE", f"{url}/eval/spaces", headers={"x-eval-space": token}
                )
                response.raise_for_status()
