"""脚本 tool 注册层单测：world_server 的脚本 API 信封与转发。

**对得上谁**：脚本函数本体已在 test_scripts_* 里逐条验过；本文件只验
**server 壳**——tool 暴露、参数转发、租约与信封 code 装配
（`set_console_factory` 注入替身，不起真模拟器）。
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest  # noqa: E402
from _doubles.world_console import StubConsole

from pokemon_agent.mcp_servers import world_server
from pokemon_agent.mcp_servers.common import _CODES


@pytest.fixture()
def console() -> StubConsole:
    c = StubConsole()
    world_server.start(_FakeWorld(), rom="fake.rom")
    world_server._lease_owner = None
    world_server.set_console_factory(lambda: c)
    return c


class _FakeWorld:
    """占位 world：脚本 tool 不经 `_w()`（console 工厂注入），给个可辨识对象即可。"""

    def get_action_space(self) -> None:
        raise AssertionError("脚本 tool 不应触碰原子层")


class _DialogConsole(StubConsole):
    """对话替身：每次按键换一屏，空屏即对话结束（advance_dialog 用）。"""

    def __init__(self, frames: list[str]) -> None:
        super().__init__()
        self._frames = frames
        self._i = 0

    def press(self, key: str) -> None:  # noqa: ARG002
        self._i = min(self._i + 1, len(self._frames) - 1)

    def read(self) -> Any:  # noqa: ANN401
        from pokemon_agent.world import ScreenText

        return ScreenText(dialog_text=self._frames[self._i])

    def scene(self) -> str:
        return "dialog" if self._frames[self._i] else "walk"


def _call(tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    from mcp.shared.memory import create_connected_server_and_client_session

    async def run() -> dict[str, Any]:
        async with create_connected_server_and_client_session(
            world_server.mcp._mcp_server
        ) as session:
            await session.initialize()
            result = await session.call_tool(tool, arguments)
            return json.loads(result.content[0].text)

    return asyncio.run(run())


def test_script_tool_registered(console: StubConsole) -> None:
    """注册表核对：14 个脚本名都在 tools/list（一脚本一 API）。"""
    from mcp.shared.memory import create_connected_server_and_client_session

    async def run() -> list[str]:
        async with create_connected_server_and_client_session(
            world_server.mcp._mcp_server
        ) as session:
            await session.initialize()
            res = await session.list_tools()
            return [t.name for t in res.tools]

    names = asyncio.run(run())
    for name in (
        "face_direction",
        "walk_to_adjacent",
        "walk_to",
        "circle_walk",
        "bounce_in_tall_grass",
        "talk_to_adjacent_npc",
        "buy_item",
        "sell_item",
        "interact_facing",
        "advance_dialog",
        "wait_until_scene",
        "exit_map",
        "heal_at_center",
        "open_menu_to",
    ):
        assert name in names, f"{name} 未注册"


def test_walk_to_adjacent_forwarding(console: StubConsole) -> None:
    """参数转发 + 信封装配：data.ok / final_pos 都在。"""
    console._walkable = {(16, 8)}
    res = _call("walk_to_adjacent", {"direction": "east", "client_id": "t"})
    assert res["ok"] is True and res["code"] == "ok"
    assert res["data"]["final_pos"]["x"] == 16
    assert "events" not in res
    assert "events" not in res["data"] and "dialog" not in res["data"]
    assert res["data"]["observations"]


def test_exit_map_exposes_runtime_dynamic_destination_over_mcp(
    console: StubConsole, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pokemon_agent.world.interface import PLAYER_CELL, TerrainMap
    from pokemon_agent.world.ram import W_LAST_MAP, W_NUM_WARPS

    class WarpMemory:
        def __getitem__(self, address: int) -> int:
            return {
                W_NUM_WARPS: 1,
                W_NUM_WARPS + 1: 8,
                W_NUM_WARPS + 2: 16,
                W_NUM_WARPS + 3: 0,
                W_NUM_WARPS + 4: 0xFF,
                W_LAST_MAP: 1,
            }.get(address, 0)

    console.memory = WarpMemory()
    original = console.terrain

    def terrain() -> TerrainMap:
        view = original()
        cells = [list(row) for row in view.cells]
        column, row = PLAYER_CELL
        cells[row][column + 1] = "D"
        return view.model_copy(update={"cells": ["".join(line) for line in cells]})

    monkeypatch.setattr(console, "terrain", terrain)

    response = _call("exit_map", {"target_warp": -1, "client_id": "t"})

    assert response["data"]["visible_exits"] == [
        {
            "index": 0,
            "kind": "door",
            "x": 16,
            "y": 8,
            "to_map": 1,
            "to_map_name": "VIRIDIAN_CITY",
            "dynamic_return": True,
        }
    ]


def test_walk_to_door_returns_destination_and_exit_map_instruction_over_mcp(
    console: StubConsole, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pokemon_agent.world.interface import PLAYER_CELL, TerrainMap
    from pokemon_agent.world.ram import W_NUM_WARPS

    class WarpMemory:
        def __getitem__(self, address: int) -> int:
            return {
                W_NUM_WARPS: 1,
                W_NUM_WARPS + 1: 8,
                W_NUM_WARPS + 2: 16,
                W_NUM_WARPS + 3: 0,
                W_NUM_WARPS + 4: 39,
            }.get(address, 0)

    console.memory = WarpMemory()
    original = console.terrain

    def terrain() -> TerrainMap:
        view = original()
        cells = [list(row) for row in view.cells]
        column, row = PLAYER_CELL
        cells[row][column + 1] = "D"
        return view.model_copy(update={"cells": ["".join(line) for line in cells]})

    monkeypatch.setattr(console, "terrain", terrain)
    monkeypatch.setattr(console, "scene", lambda: "walk")
    start = console.pos()

    response = _call("walk_to", {"x": 16, "y": 8, "client_id": "t"})

    assert response["code"] == "target_required" and console.pos() == start
    data = response["data"]
    assert data["target_exit_index"] == 0
    assert data["visible_exits"][0]["to_map_name"] == "BLUES_HOUSE"
    assert "exit_map(target_warp=0)" in data["message"]


def test_advance_dialog_envelope_uses_observations(console: StubConsole) -> None:
    """脚本信封以逐键观察携带文字，不添加单独的 dialog 报告字段。"""
    world_server.set_console_factory(lambda: _DialogConsole(["第一行\n第二行", "第三行", ""]))
    res = _call("advance_dialog", {"max_presses": 10, "client_id": "t"})

    assert res["ok"] is True and res["code"] == "ok"
    assert "dialog" not in res["data"] and "events" not in res["data"]
    assert [item["dialog_text"] for item in res["data"]["observations"]] == ["第三行", ""]
    assert res["data"]["presses"] == 2


def test_wait_until_scene_tool_waits_for_transition_to_end_without_scene_arg(
    console: StubConsole,
) -> None:
    res = _call("wait_until_scene", {"timeout_s": 1, "client_id": "t"})

    assert res["data"]["ok"] is True
    assert res["data"]["scene"] == console.scene()


def test_wait_until_scene_tool_declares_integer_timeout() -> None:
    from mcp.shared.memory import create_connected_server_and_client_session

    async def run() -> dict[str, Any]:
        async with create_connected_server_and_client_session(
            world_server.mcp._mcp_server
        ) as session:
            await session.initialize()
            tools = await session.list_tools()
            tool = next(item for item in tools.tools if item.name == "wait_until_scene")
            return tool.inputSchema["properties"]["timeout_s"]

    parameter = asyncio.run(run())

    assert parameter["type"] == "integer"
    assert parameter["default"] == 10


def test_walk_to_adjacent_blocked_envelope(console: StubConsole) -> None:
    """blocked 也是合法结局码：信封 ok=False 但不是 transport 错误。"""
    res = _call("walk_to_adjacent", {"direction": "east", "client_id": "t"})
    assert res["ok"] is False and res["code"] == "blocked"
    assert res["code"] in _CODES


def test_walk_to_npc_returns_successful_adjacent_result_over_mcp(console: StubConsole) -> None:
    """NPC 旁停结果必须穿过真实 MCP 信封而非变成工具错误。"""
    from _doubles.grid_console import GridConsole

    grid = GridConsole({(x, 8) for x in range(15, 20)}, start=(15, 8), npcs={(18, 8)})
    world_server.set_console_factory(lambda: grid)

    response = _call("walk_to", {"x": 18, "y": 8, "client_id": "t"})

    assert response["ok"] is True
    assert response["code"] == "adjacent_to_target"
    assert response["data"]["reached_target"] is False
    assert response["data"]["final_pos"]["x"] == 17


def test_buy_item_end_to_end(console: StubConsole) -> None:
    """buy_item 经 server 全链路：扣款入库都在替身上发生。"""
    res = _call("buy_item", {"item": "POKé BALL", "count": 2, "client_id": "t"})
    assert res["ok"] is True and res["code"] == "ok"
    assert res["data"]["spent"] == 400
    assert res["data"]["remaining_money"] == 2600
    assert res["data"]["stock"] == 2


def test_script_tool_takes_lease(console: StubConsole) -> None:
    """租约：第一个 client 占住后，第二个 client 的脚本调用被拒。"""
    console._walkable = {(16, 8)}
    first = _call("walk_to_adjacent", {"direction": "east", "client_id": "a"})
    assert first["ok"] is True
    second = _call("walk_to_adjacent", {"direction": "east", "client_id": "b"})
    assert second["ok"] is False and second["code"] == "rejected"


def test_release_lease_allows_next_client(console: StubConsole) -> None:
    console._walkable = {(14, 8), (15, 8), (16, 8), (17, 8)}
    _call("walk_to_adjacent", {"direction": "east", "client_id": "a"})
    _call("release_lease", {"client_id": "a"})
    again = _call("walk_to_adjacent", {"direction": "west", "client_id": "b"})
    assert again["ok"] is True


def test_script_without_keys_has_empty_observations_in_the_envelope(console: StubConsole) -> None:
    """已经面朝目标时无需按键，MCP 仍显式携带空观察列表。"""
    response = _call("face_direction", {"direction": "south", "client_id": "t"})

    assert response["data"]["observations"] == []
