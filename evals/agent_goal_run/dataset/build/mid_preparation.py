"""真实模拟器中的中期起点准备；改变存档的每个字节由构建器记录。"""

from pathlib import Path

from evals.agent_goal_run.oracle.runner import OracleConsole
from pokemon_agent.world.evaluation_readout import read_evaluation
from pokemon_agent.world.scripts.engine import ScriptRun

SHORT = Path("evals/agent_goal_run/dataset/v20261102_short_frozen_v4/states")
MACROS = Path("evals/world_script_execute/dataset/v20261021_public_mcp/states/macros")
SOURCES: tuple[Path, ...] = (
    SHORT / "knowledge_shop_interaction.state",
    Path(
        "evals/agent_goal_run/dataset/v20261102_mid_frozen/states/m3_bulbasaur_half_hp_battle.state"
    ),
    SHORT / "knowledge_shop_interaction.state",
    SHORT / "knowledge_shop_interaction.state",
    MACROS / "battle_low_hp.state",
    SHORT / "knowledge_wild_encounter.state",
    SHORT / "interact_facing.state",
    SHORT / "pc_withdraw_item.state",
    SHORT / "knowledge_shop_interaction.state",
    MACROS / "field_four_moves.state",
    MACROS / "field_four_moves.state",
    SHORT / "pc_deposit_pokemon.state",
    SHORT / "pc_withdraw_pokemon.state",
)


def key(console: OracleConsole, button: str) -> None:
    """通过现行按键等待与记录执行一次手动动作。"""
    run = ScriptRun(console, budget=1, start_map_id=console.map_id(), start_pos=console.pos())
    run.press(button)


def close(console: OracleConsole) -> None:
    """在有限按键内退出非战斗交互；无法退出明确失败。"""
    for _ in range(12):
        if (
            console.scene() in ("walk", "shop")
            and not console.read().dialog_text
            and not console.read().options
        ):
            return
        key(console, "b")
    raise RuntimeError(f"无法退出到行走：{console.scene()}")


def put_bag(console: OracleConsole, items: dict[int, int]) -> None:
    """设置完整背包列表，调用方保证数量及容量符合游戏规则。"""
    assert len(items) <= 20
    memory = console.memory
    memory[0xD31D] = len(items)
    for index, (item, quantity) in enumerate(items.items()):
        memory[0xD31E + index * 2] = item
        memory[0xD31F + index * 2] = quantity
    memory[0xD31E + len(items) * 2] = 0xFF


def money(console: OracleConsole, amount: int) -> None:
    """设置三字节 BCD 金钱，范围由调用方保证。"""
    assert 0 <= amount <= 999999
    for index, digits in enumerate(f"{amount:06d}"[i : i + 2] for i in (0, 2, 4)):
        console.memory[0xD347 + index] = int(digits, 16)


def prepare(console: OracleConsole, number: int) -> None:
    """从固定来源构造未满足目标的起点；准备过程不计入被测历史。"""
    memory = console.memory
    if number in (1, 3, 4, 9):
        close(console)
        if number == 9:
            for script, arguments in (
                ("buy_item", {"item": "ANTIDOTE", "count": 1}),
                ("shop_quit", {}),
            ):
                result = console.run_script(script, arguments)
                if not result.ok:
                    raise RuntimeError(f"背包起点交互收尾失败：{script} {result.code}")
        put_bag(console, {4: 4} if number != 9 else {i: 1 for i in range(5, 25)})
        money(console, 100 if number == 4 else 2000)
        if number == 1:
            memory[0xD16F] = 0x08
        if number == 4:
            put_bag(console, {20: 4, 11: 1})
    elif number in (2, 6):
        put_bag(console, {4: 20})
    elif number == 8:
        close(console)
        memory[0xD16C], memory[0xD16D] = 0, 12
        put_bag(console, {4: 4})
    elif number in (10, 11):
        for offset, value in enumerate((0, 4, 235)):
            memory[0xD16B + 14 + offset] = value
        memory[0xD16C], memory[0xD16D] = 0, 26
        console.run_script("walk_to", {"x": 25, "y": 34, "max_steps": 30})
        result = console.run_script("bounce_in_tall_grass", {"steps": 120})
        if not result.ok or not console.read().in_battle:
            raise RuntimeError("升级起点未触发野生战斗")
    elif number == 12:
        close(console)
        _fill_party(console)
        put_bag(console, {4: 30})
    elif number == 13:
        _prepare_box(console)
    if number == 2 and not any(m.hp < m.max_hp for m in console.world.perceive_task().ram.party):
        raise RuntimeError("捕获治疗起点必须有受伤成员")


def _fill_party(console: OracleConsole) -> None:
    """复制现有队员构造满队，副本使用独立 OT 编号和昵称避免身份碰撞。"""
    memory = console.memory
    from pokemon_agent.world.screen_text import CHARMAP

    encoding = {value: code for code, value in CHARMAP.items()}
    for index in range(2, 6):
        for offset in range(44):
            memory[0xD16B + index * 44 + offset] = memory[0xD16B + offset]
        memory[0xD164 + index] = memory[0xD164]
        memory[0xD16B + index * 44 + 12] = index
        name = f"TEAM{index}"
        for offset in range(11):
            memory[0xD2B5 + index * 11 + offset] = (
                encoding[name[offset]] if offset < len(name) else 0x50
            )
    memory[0xD163], memory[0xD16A] = 6, 0xFF


def _prepare_box(console: OracleConsole) -> None:
    """通过游戏真实存取和存档流程，把 PIDGEY 放在箱 3，再返回箱 1。"""
    actions = (
        ("pc_withdraw_pokemon", {"pokemon": "PIDGEY"}),
        ("pc_change_box", {"n": 3}),
        ("pc_deposit_pokemon", {"pokemon": "PIDGEY"}),
        ("pc_change_box", {"n": 1}),
        ("pc_log_off", {}),
    )
    for name, arguments in actions:
        result = console.run_script(name, arguments)
        if not result.ok:
            raise RuntimeError(f"准备来源箱失败：{name} {result.code} {result.data}")
    state = read_evaluation(console.memory)
    if len(state.party) != 1 or state.box_number != 1 or state.box:
        raise RuntimeError("切箱取出起点不符")
