"""脚本能力目录：全部条目、场合可用性与按名分发的唯一真源。

所有脚本交出控制权执行多步操作，共用 ScriptRun 与 ScriptResult。各文件按业务场合组织；
等待、中断、准备和收尾由脚本声明。动作空间与 tool 掩码只消费这一份可用性规则。"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from ..interface.domain import ActionEntry, ScriptParam, TaskScene
from .capture import capture_script
from .definitions import run_definition
from .engine import ScriptResult
from .flow import advance_dialog, wait_until_scene
from .interact import interact_facing, talk_to_adjacent_npc
from .menu import open_menu_to
from .movement import (
    bounce_in_tall_grass,
    circle_walk,
    face_direction,
    walk_to,
    walk_to_adjacent,
)
from .navigation import exit_map, heal_at_center
from .scenes import REGISTRY, SCRIPT_DEFINITIONS
from .shop import buy_item, sell_item

if TYPE_CHECKING:  # 只为标注：脚本函数签名统一是 (console, **args) -> ScriptResult
    from .engine import WorldConsole

# ---- 脚本条目（名字 = MCP 面的 tool 名，一脚本一 API）----

_SCRIPT_SPECS: tuple[ActionEntry, ...] = (
    ActionEntry(
        kind="script",
        name="face_direction",
        params=[ScriptParam(name="direction", type="str", description="north/south/west/east")],
        description="转身面朝一个方向（已面向则不动）。适合按键前的姿势准备。",
    ),
    ActionEntry(
        kind="script",
        name="walk_to_adjacent",
        params=[ScriptParam(name="direction", type="str", description="north/south/west/east")],
        description="向相邻格走一步；被挡报 blocked。适合只需挪一格的微调。",
    ),
    ActionEntry(
        kind="script",
        name="walk_to",
        params=[
            ScriptParam(name="x", type="int", description="当前地图目标横坐标"),
            ScriptParam(name="y", type="int", description="当前地图目标纵坐标"),
            ScriptParam(name="max_steps", type="int", default=200, description="最多执行步数"),
        ],
        description=(
            "在当前地图内按路径移动到指定坐标，逐步重读地形并绕开障碍。"
            "可用于抵达坐标、接近 NPC，或移动到可通行的非门格以扩大视野。"
            "目标是门时不会进入，应改用 exit_map 查询出口。"
        ),
        return_description=(
            "ok 表示到达坐标；adjacent_to_target 表示目标为 NPC 且已到可达相邻格，"
            "不会自动转向或对话。返回 target、target_cell、reached_target、final_pos、steps_used。"
            "exit_required 表示目标是门，未走近或进入；尚未查询时先用 exit_map(-1) 获取候选，"
            "已查询则利用已有结果决策，不重复 walk_to 同一扇门。"
            "blocked 表示本次规划未找到路线，不表示地图其他区域没有通路。"
        ),
    ),
    ActionEntry(
        kind="script",
        name="circle_walk",
        params=[
            ScriptParam(name="laps", type="int", description="绕圈返回起点的圈数"),
            ScriptParam(name="extent", type="int", default=1, description="每圈离起点的格数"),
        ],
        description="绕圈走满 laps 圈回到起点。适合踩草丛刷遇怪或来回巡逻。",
    ),
    ActionEntry(
        kind="script",
        name="bounce_in_tall_grass",
        params=[ScriptParam(name="steps", type="int", default=30, description="最多来回移动步数")],
        description="在草丛里来回蹦直到遇怪（进战斗即成功）或步数用完。适合刷野生怪。",
        return_description=(
            "code=battle_started：已遇敌并进入战斗；code=no_encounter：步数用完但未遇敌；"
            "code=rejected：起点不在草丛，并附 reason、neighbor_cells 与 visible_grass；"
            "请先 walk_to 到 visible_grass 中的一格再重试。邻格字符 G 表示草丛，v/< /> 是台阶。"
        ),
    ),
    ActionEntry(
        kind="script",
        name="talk_to_adjacent_npc",
        params=[ScriptParam(name="direction", type="str", default="", description="缺省=当前朝向")],
        description="和相邻格的 NPC 说完整段话；中途出选项冻结上报。适合固定 NPC 对话。",
    ),
    ActionEntry(
        kind="script",
        name="buy_item",
        params=[
            ScriptParam(name="item", type="str", description="要购买的道具名称"),
            ScriptParam(name="count", type="int", description="购买数量"),
        ],
        description=(
            "购买 count 个 item（限本店在售清单；钱与背包事后对账）。"
            "在店内或已打开的购买菜单时可用；若尚在店内，脚本会按本店布局走到柜台、"
            "面向店员并打开菜单，再完成购买。此脚本会完成购买，不适用于只要求打开菜单的目标。"
        ),
    ),
    ActionEntry(
        kind="script",
        name="sell_item",
        params=[
            ScriptParam(name="item", type="str", description="要出售的道具名称"),
            ScriptParam(name="count", type="int", description="出售数量"),
        ],
        description="卖掉 count 个 item（背包里须有；钱事后对账）。商店买卖菜单里可用。",
    ),
    ActionEntry(
        kind="script",
        name="interact_facing",
        params=[],
        description="对面前的东西按一次 a 看反应（读招牌、碰石头）；确认无反应也是合法结果。",
    ),
    ActionEntry(
        kind="script",
        name="advance_dialog",
        params=[
            ScriptParam(
                name="max_presses", type="int", default=30, description="最多推进对话的按键次数"
            )
        ],
        description="把当前对话框按 a 推进到结束；中途出选项冻结上报。仅在对话框里可用。",
    ),
    ActionEntry(
        kind="script",
        name="wait_until_scene",
        params=[
            ScriptParam(
                name="timeout_s", type="int", default=10, description="等待 transition 的超时秒数"
            ),
        ],
        description=(
            "timeout_s 以整数秒计；不按键干等 transition 结束，"
            "离开时成功并返回新场景，超时如实上报。"
        ),
    ),
    ActionEntry(
        kind="script",
        name="exit_map",
        params=[
            ScriptParam(
                name="target_warp",
                type="int",
                default=-1,
                description=("-1 只查询候选；非负数执行此前查询返回的对应 index。"),
            )
        ],
        description=(
            "查询当前地图的出口候选，或执行所选出口切换地图。"
            "-1 只查询、不移动；非负 index 执行查询中的候选。"
        ),
        return_description=(
            "target_required 且带 visible_exits 表示查询已返回候选；"
            "列表由当前视野可见的门和当前地图连接表的边缘出口组成，"
            "不是完整出口清单；没有目标目的地，不代表当前地图没有目标入口。"
            "候选字段：index 为本次列表内索引，kind 为 door/edge，"
            "to_map/to_map_name 为目的地（null 表示未知），"
            "dynamic_return=true 表示目的地依赖当前返回地图状态。"
            "依据目标和已知地图关系，选择直达入口或有依据的中转出口；"
            "已知不符的出口不要重复尝试，未知目的地不能视为已匹配。"
            "没有合适候选时，用地图内移动探索未查看区域或获取更多信息，不必从列表中强选；"
            "相同条件下不要重复查询。位置或地图变化导致候选可能变化时，重新查询再使用 index。"
            "no_visible_door 表示当前没有候选，应先移动探索。"
            "执行门候选后若未立即换图，脚本会在门格尝试方向键，"
            "再离开并重新进入；换图后重新观察。"
        ),
    ),
    ActionEntry(
        kind="script",
        name="heal_at_center",
        params=[
            ScriptParam(
                name="max_steps", type="int", default=60, description="最多走到护士前的步数"
            )
        ],
        description="在宝可梦中心走到位、对话、确认 YES、把队伍回满血。仅中心地图可用。",
    ),
    ActionEntry(
        kind="script",
        name="open_menu_to",
        params=[
            ScriptParam(
                name="target",
                type="str",
                description="POKéDEX/POKéMON/ITEM/SAVE/OPTION/EXIT",
            )
        ],
        description="打开 start 菜单并把光标移到 target 选中。适合进子菜单前的导航。",
    ),
)

SCRIPT_SPECS: dict[str, ActionEntry] = {
    **{e.name: e for e in _SCRIPT_SPECS},
    **{name: defn.spec for name, defn in SCRIPT_DEFINITIONS.items()},
}
"""全部脚本条目（名字 → 条目），按场合配置。掩码按场合过滤，不直接展开这份表。"""

# ---- 场合可用性（唯一一份规则）----

_SHOP_SCRIPTS = frozenset({"buy_item", "sell_item"})
_FIELD_SCRIPTS: frozenset[str] = (
    frozenset(e.name for e in _SCRIPT_SPECS) - _SHOP_SCRIPTS - {"wait_until_scene"}
)
_DIALOG_SCRIPTS = frozenset({"advance_dialog"})
_INTERNAL_SCRIPTS = frozenset({"shop_buy", "shop_sell"})
"""只经 `buy_item` / `sell_item` 组合调用、不单独给模型的脚本（外层负责白名单与对账）。"""

SCENE_SCRIPTS: dict[str, frozenset[str]] = {
    "walk": _FIELD_SCRIPTS,
    "dialog": _DIALOG_SCRIPTS,
    TaskScene.SHOP.value: _FIELD_SCRIPTS | _SHOP_SCRIPTS,
    TaskScene.START_MENU.value: frozenset({"open_menu_to"}),
    "transition": frozenset({"wait_until_scene"}),
    **{
        scene.value: (frozenset(defs) - _INTERNAL_SCRIPTS)
        | (_SHOP_SCRIPTS if scene is TaskScene.SHOP_ITEMS else frozenset())
        for scene, defs in REGISTRY.items()
    },
}
"""场合 → 此刻可用的脚本名集合。walk 给脚本、dialog 给对话推进类、transition 给等待。
各仅开放脚本的场合给
本场合的脚本（商店另加 `buy_item` / `sell_item`）；不在表里的场合一律不给脚本。"""

for _definition in SCRIPT_DEFINITIONS.values():
    for _entry_scene in _definition.entry_scenes:
        SCENE_SCRIPTS[_entry_scene.value] = SCENE_SCRIPTS.get(_entry_scene.value, frozenset()) | {
            _definition.spec.name
        }


def script_entries(scene: str) -> list[ActionEntry]:
    """本场合可用的脚本条目（`compute_action_space` 使用）。"""
    names = SCENE_SCRIPTS.get(scene, frozenset())
    return [SCRIPT_SPECS[name] for name in SCRIPT_SPECS if name in names]


def script_entry(name: str) -> ActionEntry | None:
    """按名字取脚本条目；不是脚本名为 None。"""
    return SCRIPT_SPECS.get(name)


# ---- 分发：名字 → 脚本函数（server 的脚本 tool、`WorldConsole.run_script` 共用）----


def _defined_func(name: str) -> Callable[..., ScriptResult]:
    """把一个声明式脚本接到统一按名调用入口。"""

    def run(console: WorldConsole, **args: str | int) -> ScriptResult:
        return run_definition(console, SCRIPT_DEFINITIONS[name], dict(args))

    return run


SCRIPT_FUNCS: dict[str, Callable[..., ScriptResult]] = {
    "face_direction": face_direction,
    "walk_to_adjacent": walk_to_adjacent,
    "walk_to": walk_to,
    "circle_walk": circle_walk,
    "bounce_in_tall_grass": bounce_in_tall_grass,
    "talk_to_adjacent_npc": talk_to_adjacent_npc,
    "buy_item": buy_item,
    "sell_item": sell_item,
    "interact_facing": interact_facing,
    "advance_dialog": advance_dialog,
    "wait_until_scene": wait_until_scene,
    "exit_map": exit_map,
    "heal_at_center": heal_at_center,
    "open_menu_to": open_menu_to,
    **{name: _defined_func(name) for name in SCRIPT_DEFINITIONS},
}


def run_script_by_name(
    console: WorldConsole, name: str, args: dict[str, str | int]
) -> ScriptResult:
    """按名执行脚本，供 server tool / `WorldConsole.run_script` 共用；未知名字断言失败。"""
    func = SCRIPT_FUNCS.get(name)
    assert func is not None, f"unknown script {name!r}"
    return func(console, **args)


SCRIPT_FUNCS = {name: capture_script(function) for name, function in SCRIPT_FUNCS.items()}


__all__ = [
    "SCRIPT_SPECS",
    "SCENE_SCRIPTS",
    "SCRIPT_FUNCS",
    "script_entries",
    "script_entry",
    "run_script_by_name",
]
