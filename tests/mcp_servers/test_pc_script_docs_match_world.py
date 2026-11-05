"""`pc_*` 的 MCP docstring 必须与 world 定义的 `description` 逐字相同。

两处是**平行副本**：world 侧 `PC_SCRIPTS[...].spec.description` 进 action space 与 prompt，
MCP 侧 `world_script_tools/pc_items.py`、`pc_pokemon.py` 的 docstring 进 tool schema。
今天一致只是巧合——改一处忘另一处，模型看到的两份说明就会互相矛盾。所以用测试钉住，
不靠人记。MCP 名带 `pc_` 前缀、world 名不带，映射按 `pc_{name}` 取。
"""

from __future__ import annotations

import asyncio

from mcp.server.fastmcp import FastMCP
from mcp.shared.memory import create_connected_server_and_client_session

from pokemon_agent.mcp_servers.world_script_tools import pc_items, pc_pokemon
from pokemon_agent.world.scripts.scenes.pc import PC_SCRIPTS

PC_SCRIPT_NAMES = (
    "withdraw_item",
    "deposit_item",
    "toss_item",
    "withdraw_pokemon",
    "deposit_pokemon",
    "change_box",
    "log_off",
)


def _tool_descriptions() -> dict[str, str]:
    """起一个只挂了两个 pc 场合模块的 FastMCP，读回 tools/list 里的描述。"""
    mcp = FastMCP("pc_script_docs")

    def execute(*_args: object, **_kwargs: object) -> dict[str, object]:
        return {}

    pc_items.register(mcp, execute)
    pc_pokemon.register(mcp, execute)

    async def run() -> dict[str, str]:
        async with create_connected_server_and_client_session(mcp._mcp_server) as session:
            await session.initialize()
            tools = await session.list_tools()
            return {tool.name: tool.description or "" for tool in tools.tools}

    return asyncio.run(run())


def test_mcp_docstrings_match_world_descriptions() -> None:
    tools = _tool_descriptions()

    for name in PC_SCRIPT_NAMES:
        assert tools[f"pc_{name}"] == PC_SCRIPTS[name].spec.description, name


def test_every_pc_description_states_applicability_and_preconditions() -> None:
    """七条都按“用途 + 可用于 + 不适用/前置”写；`log_off` 也如实写了挂起页的行为。"""
    for name in PC_SCRIPT_NAMES:
        text = PC_SCRIPTS[name].spec.description
        assert "可用于" in text, name
        assert "不适用/前置" in text, name
