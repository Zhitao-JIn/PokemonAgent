"""pc_pokemon 场合的显式 MCP 脚本 API。"""

from typing import Any

from mcp.server.fastmcp import FastMCP

from .types import ScriptExecutor


def register(mcp: FastMCP, execute: ScriptExecutor) -> None:
    """注册现有脚本签名；执行、租约和报告由注入回调处理。"""

    @mcp.tool()
    def pc_withdraw_pokemon(pokemon: str, client_id: str | None = None) -> dict[str, Any]:
        # fmt: off
        (
            "从当前箱取一只到队伍（队伍满 6 只不能取）。"
            "可用于：PC 主菜单（脚本自己选 SOMEONE's PC，即第一项），"
            "或已选中 SOMEONE's PC、屏幕正显示其 `Accessed …` 的挂起页。"
            "不适用/前置：入口若挂着另一台 PC 的 `Accessed …`，脚本一键不按、直接失败，"
            "并报出挂起项与期望项，应先用按键退回主菜单再调用。"
        )
        # fmt: on
        return execute("pc_withdraw_pokemon", client_id, {"pokemon": pokemon})

    @mcp.tool()
    def pc_deposit_pokemon(pokemon: str, client_id: str | None = None) -> dict[str, Any]:
        # fmt: off
        (
            "把队伍里的一只存进当前箱（队伍只剩一只不能存）。"
            "可用于：PC 主菜单（脚本自己选 SOMEONE's PC，即第一项），"
            "或已选中 SOMEONE's PC、屏幕正显示其 `Accessed …` 的挂起页。"
            "不适用/前置：入口若挂着另一台 PC 的 `Accessed …`，脚本一键不按、直接失败，"
            "并报出挂起项与期望项，应先用按键退回主菜单再调用。"
        )
        # fmt: on
        return execute("pc_deposit_pokemon", client_id, {"pokemon": pokemon})

    @mcp.tool()
    def pc_change_box(n: int, client_id: str | None = None) -> dict[str, Any]:
        # fmt: off
        (
            "换当前箱（游戏会存一次档）。可用于：PC 主菜单（脚本自己选 SOMEONE's PC，即第一项），"
            "或已选中 SOMEONE's PC、屏幕正显示其 `Accessed …` 的挂起页。"
            "不适用/前置：入口若挂着另一台 PC 的 `Accessed …`，脚本一键不按、直接失败，"
            "并报出挂起项与期望项，应先用按键退回主菜单再调用。"
        )
        # fmt: on
        return execute("pc_change_box", client_id, {"n": n})

    @mcp.tool()
    def pc_log_off(client_id: str | None = None) -> dict[str, Any]:
        # fmt: off
        (
            "关上 PC。可用于：PC 主菜单。"
            "不适用/前置：入口还挂着 `Accessed …` 时，脚本会替你把对话推完并落进那台 PC 的子菜单，"
            "随后报「没等到：PC 主菜单对话结束」失败；请先用按键退回主菜单。"
        )
        # fmt: on
        return execute("pc_log_off", client_id, {})
