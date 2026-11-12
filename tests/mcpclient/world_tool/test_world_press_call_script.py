"""评测侧直连口：`press` / `call_script` 不做掩码断言，`client_id` 三级优先级。"""

from __future__ import annotations

from typing import Any

import pytest

from pokemon_agent.mcpclient.client import McpToolError
from pokemon_agent.mcpclient.world_tool import WorldMcpTool


class _FakeClient:
    """只记下门面发出的调用，按需返回固定信封或抛异常。"""

    def __init__(
        self, result: dict[str, Any] | None = None, error: Exception | None = None
    ) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self._result = result
        self._error = error

    def call_tool_sync(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, arguments))
        if self._error is not None:
            raise self._error
        assert self._result is not None, "no canned result"
        return self._result


def test_press_sends_step_with_client_id_and_settle_without_mask_lookup(
    tool: WorldMcpTool, client: Any, world: Any
) -> None:
    """press 直接发 step、带 client_id 与 settle；不做掩码断言（无 get_action_space 调用）。"""
    tool.press("up", settle=False)

    assert client.calls == [
        (
            "step",
            {
                "key": "up",
                "settle": False,
                "enforce_mask": False,
                "client_id": "test-runner",
            },
        )
    ]
    assert world.calls[-1] == ("step", ("up", False))


def test_call_script_returns_full_envelope_without_raising_on_non_ok() -> None:
    """脚本失败码不抛异常，信封照回。"""
    envelope = {
        "ok": False,
        "code": "blocked",
        "data": {"ok": False, "code": "blocked", "calls": []},
        "events": [],
    }
    client = _FakeClient(result=envelope)
    tool = WorldMcpTool(client, client_id="eval")

    result = tool.call_script("walk_to_adjacent", {"direction": "north"})

    assert result is envelope
    assert client.calls == [("walk_to_adjacent", {"direction": "north", "client_id": "eval"})]


def test_call_script_propagates_server_side_error() -> None:
    """server 侧异常（McpToolError）向上传递。"""
    client = _FakeClient(error=McpToolError("server boom"))
    tool = WorldMcpTool(client, client_id="eval")

    with pytest.raises(McpToolError, match="server boom"):
        tool.call_script("shop_quit", {})


def test_build_requires_client_id_and_ignores_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """租约身份必须显式传入，旧环境变量不影响装配结果。"""
    from pokemon_agent.mcpclient import client as mcp_client

    class FakeClient:
        def __init__(self, endpoint, *, request_timeout):
            self.endpoint = endpoint

        def start(self) -> None:
            pass

    monkeypatch.setenv("MCP_WORLD_CLIENT_ID", "stale-environment-value")
    monkeypatch.setattr(mcp_client, "McpClient", FakeClient)
    monkeypatch.setattr(mcp_client, "mcp_endpoint", lambda url: url)

    with pytest.raises(TypeError, match="client_id"):
        WorldMcpTool.build(world_server_url="http://world.fake", request_timeout=300.0)

    tool = WorldMcpTool.build(
        world_server_url="http://world.fake",
        request_timeout=300.0,
        client_id="configured-id",
    )

    assert tool.client_id == "configured-id"
