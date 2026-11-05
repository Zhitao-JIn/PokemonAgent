"""pc_items 场合的显式 MCP 脚本 API。"""

from typing import Any

from mcp.server.fastmcp import FastMCP

from .types import ScriptExecutor


def register(mcp: FastMCP, execute: ScriptExecutor) -> None:
    """注册现有脚本签名；执行、租约和报告由注入回调处理。"""

    @mcp.tool()
    def pc_withdraw_item(item: str, quantity: int, client_id: str | None = None) -> dict[str, Any]:
        # fmt: off
        (
            "从 PC 取道具到背包。可用于：PC 主菜单（脚本自己选主角的 PC，即第二项），"
            "或已选中主角的 PC、屏幕正显示其 `Accessed …` 的挂起页。"
            "不适用/前置：入口若挂着另一台 PC 的 `Accessed …`，脚本一键不按、直接失败，"
            "并报出挂起项与期望项，应先用按键退回主菜单再调用。"
        )
        # fmt: on
        return execute("pc_withdraw_item", client_id, {"item": item, "quantity": quantity})

    @mcp.tool()
    def pc_deposit_item(item: str, quantity: int, client_id: str | None = None) -> dict[str, Any]:
        # fmt: off
        (
            "把背包里的道具存进 PC。可用于：PC 主菜单（脚本自己选主角的 PC，即第二项），"
            "或已选中主角的 PC、屏幕正显示其 `Accessed …` 的挂起页。"
            "不适用/前置：入口若挂着另一台 PC 的 `Accessed …`，脚本一键不按、直接失败，"
            "并报出挂起项与期望项，应先用按键退回主菜单再调用。"
        )
        # fmt: on
        return execute("pc_deposit_item", client_id, {"item": item, "quantity": quantity})

    @mcp.tool()
    def pc_toss_item(item: str, quantity: int, client_id: str | None = None) -> dict[str, Any]:
        # fmt: off
        (
            "丢掉 PC 里的道具；重要道具不能丢。可用于：PC 主菜单（脚本自己选主角的 PC，即第二项），"
            "或已选中主角的 PC、屏幕正显示其 `Accessed …` 的挂起页。"
            "不适用/前置：入口若挂着另一台 PC 的 `Accessed …`，脚本一键不按、直接失败，"
            "并报出挂起项与期望项，应先用按键退回主菜单再调用。"
        )
        # fmt: on
        return execute("pc_toss_item", client_id, {"item": item, "quantity": quantity})
