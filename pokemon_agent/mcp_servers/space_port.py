"""评测空间注册表的服务端契约。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol, TypeVar

from pokemon_agent.memory.recall import MemoryCapability

Result = TypeVar("Result")


class SpacePort(Protocol):
    """按凭据隔离 memory 操作和生命周期。"""

    def create(self, files: dict[str, bytes]) -> str:
        """原子创建空间并返回凭据；文件不合法或初始化失败时抛异常。

        调用方保证文件来自本次评测，大小和路径由实现校验。
        """
        ...

    def call(self, token: str, operation: Callable[[MemoryCapability], Result]) -> Result:
        """在对应空间执行操作；凭据无效或空间关闭时抛 KeyError。

        调用方保证 operation 不保留 capability 引用。
        """
        ...

    def close(self, token: str) -> None:
        """拒绝后续操作，等待在途调用并删除本空间；无效凭据抛 KeyError。"""
        ...
