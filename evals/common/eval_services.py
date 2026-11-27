"""评测专用 world 服务生命周期。"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import httpx

from evals.paths import REPO_ROOT

__all__ = ["eval_services"]


def available_port() -> int:
    """选择本机空端口；启动时若发生竞争由子进程明确报错。"""
    with socket.socket() as connection:
        connection.bind(("127.0.0.1", 0))
        return int(connection.getsockname()[1])


def start_process(
    arguments: list[str],
    log: Path,
    environment: dict[str, str],
    *,
    executable: list[str] | None = None,
) -> subprocess.Popen[bytes]:
    """启动无窗口子进程；独占日志文件，不打印部署凭据。"""
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("xb") as stream:
        return subprocess.Popen(
            [*(executable or [sys.executable, "-B"]), *arguments],
            cwd=REPO_ROOT,
            env=environment,
            stdout=stream,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )


def wait_ready(
    process: subprocess.Popen[bytes], address: str, *, require_ready: bool = True
) -> None:
    """最多等待 60 秒探活；退出、坏状态或超时显式失败。"""
    deadline = time.monotonic() + 60
    with httpx.Client(timeout=2, trust_env=False) as client:
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"service exited: {process.returncode}; see capture logs")
            try:
                response = client.get(address + "/health")
            except httpx.TransportError:
                time.sleep(0.5)
                continue
            if response.is_success:
                payload = response.json()
                if payload.get("ready") if require_ready else payload.get("status") == "ok":
                    return
            time.sleep(0.5)
    raise TimeoutError(f"service not ready: {address}")


def stop_process(process: subprocess.Popen[bytes]) -> None:
    """只停止本工具持有的子进程；已经结束的进程不再操作。"""
    if process.poll() is None:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW,
                check=False,
            )
            process.wait(timeout=15)
            return
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)


@contextmanager
def eval_services(
    *,
    world: bool,
    export_env: bool = True,
) -> Iterator[dict[str, str]]:
    """启动本次评测需要的隔离服务，并在离开时恢复环境与清理资源。"""
    root = Path(tempfile.mkdtemp(prefix="pokemon-eval-services-"))
    process: subprocess.Popen[bytes] | None = None
    logs: list[Path] = []
    exported: dict[str, str | None] = {}
    exported_env = False
    try:
        env: dict[str, str] = {"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        if world:
            process = _start_world(root, env, logs)
            if process is not None:
                wait_ready(process, env["MCP_WORLD_SERVER_URL"])
        if export_env:
            for key, value in env.items():
                exported[key] = os.environ.get(key)
                os.environ[key] = value
            exported_env = True
        yield env
    finally:
        if exported_env:
            _restore_environment(exported)
        try:
            if process is not None:
                stop_process(process)
        finally:
            try:
                _copy_logs(logs)
            finally:
                shutil.rmtree(root, ignore_errors=True)


def _start_world(
    root: Path, env: dict[str, str], logs: list[Path]
) -> subprocess.Popen[bytes] | None:
    """复用已有 world 地址，或启动隔离进程。"""
    variable = "MCP_WORLD_SERVER_URL"
    if existing := os.environ.get(variable):
        print(f"eval_services: reusing {variable}={existing}")
        env[variable] = existing
        return None

    port = available_port()
    env[variable] = f"http://127.0.0.1:{port}"
    child_env = {**os.environ, **env, "PYTHONPATH": str(REPO_ROOT), "PYTHONUNBUFFERED": "1"}
    log = root / "world.log"
    logs.append(log)
    return start_process(
        [
            "-m",
            "pokemon_agent.mcp_servers.world_server",
            "--rom",
            str(REPO_ROOT / "assets" / "rom"),
            "--port",
            str(port),
        ],
        log,
        child_env,
    )


def _restore_environment(previous: dict[str, str | None]) -> None:
    """恢复导出前的变量值与缺失状态。"""
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _copy_logs(logs: list[Path]) -> None:
    """把本次启动服务的日志复制到带时间戳的评测产物目录。"""
    existing = [path for path in logs if path.is_file()]
    if not existing:
        return
    destination = (
        REPO_ROOT / "eval_results" / "eval_runs" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    )
    destination.mkdir(parents=True, exist_ok=False)
    for path in existing:
        shutil.copy2(path, destination / path.name)
