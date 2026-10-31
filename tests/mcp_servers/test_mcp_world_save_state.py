"""验证 world MCP 的状态保存请求与错误通道。"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from mcp.shared.memory import create_connected_server_and_client_session

from pokemon_agent.mcp_servers import world_server
from pokemon_agent.schemas.harness.communication.FromHarnessToGameToolSaveStateReq import (
    FromHarnessToGameToolSaveStateReq,
)


class _SaveWorld:
    def save_state(self, path: str) -> tuple[str, int]:
        target = Path(path).resolve()
        target.write_bytes(b"mcp-state")
        return str(target), target.stat().st_size


async def _call_save_state(path: str) -> Any:
    async with create_connected_server_and_client_session(
        world_server.mcp._mcp_server
    ) as session:
        await session.initialize()
        return await session.call_tool("save_state", {"path": path})


def test_save_state_mcp_returns_existing_response_shape(tmp_path: Path) -> None:
    world_server.start(_SaveWorld(), rom="fake.rom")  # type: ignore[arg-type]
    target = tmp_path / "saved.state"

    result = asyncio.run(_call_save_state(str(target)))

    assert result.isError is False
    assert result.structuredContent["data"] == {
        "path": str(target.resolve()),
        "size": len(b"mcp-state"),
    }
    assert FromHarnessToGameToolSaveStateReq(path=str(target)).path == str(target)
    assert target.read_bytes() == b"mcp-state"


def test_save_state_mcp_returns_tool_error_for_missing_directory(tmp_path: Path) -> None:
    world_server.start(_SaveWorld(), rom="fake.rom")  # type: ignore[arg-type]
    target = tmp_path / "missing" / "saved.state"

    result = asyncio.run(_call_save_state(str(target)))

    assert result.isError is True
    assert not target.exists()
