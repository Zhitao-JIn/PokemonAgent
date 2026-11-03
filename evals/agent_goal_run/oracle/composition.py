"""十三条组合的确定性参考操作；只给评测，不注入模型输入。"""

from .adaptive import _approach_customer
from .composition_console import CompositionConsole


def call(console: CompositionConsole, script: str, **arguments: str | int) -> None:
    """执行一项参考操作，无法继续时保留原失败并抛出。"""
    result = console.run_script(script, arguments)
    if script == "open_menu_to" and result.code == "wrong_scene":
        result = console.run_script(script, arguments)
    if result.code == "exit_required" and script == "walk_to":
        query = console.run_script("exit_map", {"target_warp": -1})
        candidate = next(
            (
                entry
                for entry in query.data.get("visible_exits", [])
                if entry.get("x") == arguments["x"] and entry.get("y") == arguments["y"]
            ),
            None,
        )
        if candidate is None:
            raise RuntimeError(f"目标门不在候选中：{query.data}")
        result = console.run_script("exit_map", {"target_warp": candidate["index"]})
    observed_dialogue = result.code == "no_response" and any(
        o.dialog_text for o in result.observations
    )
    if (
        not result.ok
        and not observed_dialogue
        and result.code not in {"map_changed", "choice_presented", "battle_started"}
    ):
        raise RuntimeError(f"{script}: {result.code}: {result.data}")


def close(console: CompositionConsole) -> None:
    """退出交互，保留每个手动按键与观测。"""
    for _ in range(20):
        if (
            console.scene() in {"walk", "shop"}
            and not console.read().dialog_text
            and not console.read().options
        ):
            return
        console.manual("a" if console.read().dialog_text and not console.read().options else "b")
    raise RuntimeError(f"无法收尾：{console.scene()}")


def execute(console: CompositionConsole, number: int) -> None:
    """从冻结起点执行参考解，不修改内存，不将参考步骤传给模型。"""
    if number in (1, 3, 4, 9):
        _commerce(console, number)
    elif number in (8, 12, 13):
        _pc_work(console, number)
    elif number == 2:
        _capture(console, naming=False)
        _heal(console)
    elif number == 5:
        call(console, "battle_switch", pokemon="PIDGEY")
        for _ in range(12):
            if not console.read().in_battle:
                break
            call(console, "battle_run")
        _heal(console)
    elif number == 6:
        call(console, "bounce_in_tall_grass", steps=120)
        _capture(console, naming=True)
    elif number == 7:
        call(console, "interact_facing")
        close(console)
        call(console, "walk_to", x=13, y=5, max_steps=60)
    elif number in (10, 11):
        _level(console, number)
    close(console)


def _commerce(console: CompositionConsole, number: int) -> None:
    """执行本组连贯工作的参考解。"""
    if number == 1:
        call(console, "buy_item", item="ANTIDOTE", count=1)
        call(console, "shop_quit")
        call(console, "open_menu_to", target="ITEM")
        call(console, "bag_use", item="ANTIDOTE", pokemon="BULBASAUR")
    elif number == 3:
        for picture in (4, 7):
            direction = _approach_customer(console, picture)
            call(console, "talk_to_adjacent_npc", direction=direction)
            close(console)
        call(console, "buy_item", item="ANTIDOTE", count=1)
        call(console, "shop_quit")
    elif number == 4:
        call(console, "sell_item", item="POTION", count=2)
        call(console, "buy_item", item="POKé BALL", count=2)
        call(console, "shop_quit")
    elif number == 9:
        call(console, "open_menu_to", target="ITEM")
        call(console, "bag_toss", item="POTION", quantity=1)
        close(console)
        call(console, "buy_item", item="POKé BALL", count=2)
        call(console, "shop_quit")


def _pc_work(console: CompositionConsole, number: int) -> None:
    """执行本组连贯工作的参考解。"""
    if number == 8:
        _open_pc(console)
        call(console, "pc_withdraw_item", item="POTION", quantity=1)
        call(console, "pc_log_off")
        call(console, "open_menu_to", target="ITEM")
        call(console, "bag_use", item="POTION", pokemon="BULBASAUR")
    elif number == 12:
        _open_pc(console)
        call(console, "pc_deposit_pokemon", pokemon="PIDGEY")
        call(console, "pc_log_off")
        call(console, "walk_to", x=3, y=7, max_steps=100)
        call(console, "walk_to", x=20, y=35, max_steps=160)
        _exit_to_map(console, 12)
        call(console, "walk_to", x=13, y=8, max_steps=160)
        if not console.read().in_battle:
            call(console, "bounce_in_tall_grass", steps=120)
        _capture(console, naming=False)
    elif number == 13:
        _open_pc(console)
        call(console, "pc_change_box", n=3)
        call(console, "pc_withdraw_pokemon", pokemon="PIDGEY")
        call(console, "pc_log_off")
        call(console, "open_menu_to", target="POKéMON")
        call(console, "party_switch", a="BULBASAUR", b="PIDGEY")


def _open_pc(console: CompositionConsole) -> None:
    """推进 PC 开机提示到主菜单，不提前选择任何业务操作。"""
    for _ in range(8):
        if console.scene() == "pc":
            return
        console.manual("a")
    raise RuntimeError("未能打开 PC")


def _exit_to_map(console: CompositionConsole, destination: int) -> None:
    """查询真实出口候选，再执行通往目标地图的一项。"""
    query = console.run_script("exit_map", {"target_warp": -1})
    candidate = next(
        (
            entry
            for entry in query.data.get("visible_exits", [])
            if entry.get("to_map") == destination
        ),
        None,
    )
    if candidate is None:
        raise RuntimeError(f"没有通往 {destination} 的出口：{query.data}")
    call(console, "exit_map", target_warp=candidate["index"])


def _capture(console: CompositionConsole, *, naming: bool) -> None:
    """允许重投，从真实捕获后的 YES/NO 进入命名或拒绝；不指定削弱。"""
    initial = len(console.world.perceive_task().ram.party)
    for _ in range(20):
        if len(console.world.perceive_task().ram.party) > initial:
            break
        if console.scene() != "battle_menu":
            console.manual("a")
            continue
        call(console, "battle_use_item", item="POKé BALL")
    for _ in range(20):
        if console.read().options == ["YES", "NO"]:
            if not naming:
                console.manual("down")
            console.manual("a")
            break
        console.manual("a")
    if naming:
        call(console, "naming_enter_name", name="ZHITAO")
    close(console)


def _heal(console: CompositionConsole) -> None:
    """当前 Route 1 北上常青市，再进入中心治疗。"""
    close(console)
    call(console, "walk_to", x=13, y=0, max_steps=160)
    call(console, "walk_to", x=23, y=25, max_steps=160)
    call(console, "heal_at_center", max_steps=100)


def _level(console: CompositionConsole, number: int) -> None:
    """赢得本场野生战斗，处理由实际经验触发的学习机会。"""
    for _ in range(20):
        if console.scene() == "learn_move":
            break
        if console.scene() == "battle_menu":
            call(console, "battle_fight", move="TACKLE")
        else:
            console.manual("a")
    if console.scene() != "learn_move":
        raise RuntimeError("获胜后未出现预期学招")
    if number == 10:
        call(console, "learn_forget", move="GUST")
    else:
        call(console, "learn_skip")
