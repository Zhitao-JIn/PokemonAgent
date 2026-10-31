"""field_places 的显式 MCP 脚本 API。"""

from typing import Any

from mcp.server.fastmcp import FastMCP

from .types import ScriptExecutor


def register(mcp: FastMCP, execute: ScriptExecutor) -> None:
    """注册现有签名；租约与执行由 server 注入。"""

    @mcp.tool()
    def buy_item(item: str, count: int, client_id: str | None = None) -> dict[str, Any]:
        """脚本 buy_item：按 tables 在售表买道具；终态对账（扣款/入库）→ verify_failed 兜底。"""
        return execute("buy_item", client_id, {"item": item, "count": count})

    @mcp.tool()
    def sell_item(item: str, count: int, client_id: str | None = None) -> dict[str, Any]:
        """脚本 sell_item：把背包道具卖给店（卖价=买价一半）；终态对账 → verify_failed 兜底。"""
        return execute("sell_item", client_id, {"item": item, "count": count})

    @mcp.tool()
    def exit_map(target_warp: int = -1, client_id: str | None = None) -> dict[str, Any]:
        """先传 -1 查看本帧可见 D 门坐标；没有可见 D 或边缘出口时返回 no_visible_door。

        按坐标选索引再调用。

        脚本走到 D，未立即换图则留在 D 上朝相邻 # 按键；仍未换图则离开并重新踩入 D。
        换图后重新查看。
        """
        return execute("exit_map", client_id, {"target_warp": target_warp})

    @mcp.tool()
    def heal_at_center(max_steps: int = 60, client_id: str | None = None) -> dict[str, Any]:
        """脚本 heal_at_center：宝可梦中心回满血（走到护士前→面朝护士→对话→机械确认"""
        return execute("heal_at_center", client_id, {"max_steps": max_steps})
