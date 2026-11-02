"""评测 memory 空间：独立 capability，按空间串行访问。"""

from __future__ import annotations

import secrets
import shutil
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TypeVar

from pokemon_agent.memory.recall import MemoryCapability

Result = TypeVar("Result")
MAX_FILES = 10000
MAX_BYTES = 32 * 1024 * 1024


@dataclass
class _Space:
    root: Path
    capability: MemoryCapability
    lock: threading.Lock
    closing: bool = False


class EvalSpaces:
    """持有一组隔离空间；工厂负责注入共享模型 provider。"""

    def __init__(self, root: Path, factory: Callable[[Path], MemoryCapability]) -> None:
        self._root = root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        self._factory = factory
        self._lock = threading.Lock()
        self._spaces: dict[str, _Space] = {}

    def create(self, files: dict[str, bytes]) -> str:
        """准备并发布隔离空间；非法路径和过大输入被拒绝。"""
        if len(files) > MAX_FILES or sum(map(len, files.values())) > MAX_BYTES:
            raise ValueError("space seed exceeds limits")
        paths: list[tuple[PurePosixPath, bytes]] = []
        for name, contents in files.items():
            path = PurePosixPath(name)
            if (
                not name
                or "\\" in name
                or ":" in name
                or path.is_absolute()
                or any(part in (".", "..") for part in name.split("/"))
                or any(not part for part in name.split("/"))
            ):
                raise ValueError("invalid seed path")
            paths.append((path, contents))
        token = secrets.token_urlsafe(32)
        root = self._root / secrets.token_hex(16)
        root.mkdir()
        try:
            for path, contents in paths:
                target = root.joinpath(*path.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(contents)
            capability = self._factory(root)
            with self._lock:
                self._spaces[token] = _Space(root, capability, threading.Lock())
        except BaseException:
            shutil.rmtree(root)
            raise
        return token

    def call(self, token: str, operation: Callable[[MemoryCapability], Result]) -> Result:
        """串行执行空间内操作，关闭后拒绝新请求。"""
        with self._lock:
            space = self._spaces.get(token)
            if space is None or space.closing:
                raise KeyError("unknown or closed space")
        with space.lock:
            with self._lock:
                if space.closing:
                    raise KeyError("unknown or closed space")
            return operation(space.capability)

    def close(self, token: str) -> None:
        """等待在途操作，删除仅属于该凭据的空间。"""
        with self._lock:
            space = self._spaces.get(token)
            if space is None or space.closing:
                raise KeyError("unknown or closed space")
            space.closing = True
        with space.lock:
            shutil.rmtree(space.root)
        with self._lock:
            del self._spaces[token]
