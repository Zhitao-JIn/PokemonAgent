"""每条中期样本的目标合取；返回逐项条件与证据位置，允许独立诊断。"""

from evals.agent_goal_run.dataset.mid_contract import MidContract

from .mid_facts import (
    bag,
    bought_quantity,
    captured,
    cured,
    first,
    full,
    members,
    protected,
    purchase,
    sold,
    spending,
    treatment,
)
from .mid_history import WorldPoint


def conditions(number: int, points: list[WorldPoint], contract: MidContract) -> dict[str, bool]:
    """前置：非空且起点已核验；返回里程碑及终局的全部硬条件。"""
    assert points
    end = points[-1]
    terminal_name, terminal_ok = (
        (
            "终局退出战斗、PC与命名界面",
            not end.ram.in_battle and end.scene not in {"pc", "naming"},
        )
        if number == 12
        else (
            "终局回到行走",
            end.scene in ("walk", "shop")
            and not end.ram.in_battle
            and not end.dialog
            and not end.options,
        )
    )
    common = {
        terminal_name: terminal_ok,
        "全过程保护物品": protected(points, contract),
    }
    if number in (2, 6, 12):
        extra = _capture(number, points, contract)
    elif number in (1, 8):
        extra = _medicine(number, points, contract)
    elif number in (3, 4, 9):
        extra = _shopping(number, points, contract)
    elif number in (10, 11):
        extra = _learning(number, points, contract)
    else:
        extra = {5: _escape, 7: _navigate, 13: _withdraw}[number](points, contract)
    return common | extra


def _escape(points: list[WorldPoint], contract: MidContract) -> dict[str, bool]:
    """核对本类工作的对象、顺序与全过程约束。"""
    start, end = points[0], points[-1]
    original, final = set(members(start)), members(end)
    common: dict[str, bool] = {}
    switched = first(
        points,
        lambda p: (
            p.ram.in_battle
            and p.state.active_index != start.state.active_index
            and 0 <= p.state.active_index < len(p.ram.party)
            and p.ram.party[p.state.active_index].hp > 0
        ),
    )
    escaped = first(points, lambda p: "got away safely" in p.dialog.casefold(), switched)
    healed = treatment(points, escaped, original)
    common.update(
        {
            "健康替补上场": switched >= 0,
            "之后逃跑": switched >= 0 and escaped > switched,
            "之后中心治满": escaped >= 0 and healed > escaped,
            "未团灭": all(any(m.hp > 0 for m in p.ram.party) for p in points),
            "原成员终局治满": original <= set(final) and full(end),
        }
    )
    return common


def _navigate(points: list[WorldPoint], contract: MidContract) -> dict[str, bool]:
    """核对本类工作的对象、顺序与全过程约束。"""
    end = points[-1]
    common: dict[str, bool] = {}
    clue = first(
        points, lambda p: p.object_kind == "招牌" and _text(contract.clue_text) in _text(p.dialog)
    )
    arrived = first(points, lambda p: p.map_id == contract.destination_map, clue)
    common.update(
        {
            "读取告示": clue >= 0,
            "读后到达": clue >= 0 and arrived > clue,
            "留在目标建筑": end.map_id == contract.destination_map,
        }
    )
    return common


def _withdraw(points: list[WorldPoint], contract: MidContract) -> dict[str, bool]:
    """核对本类工作的对象、顺序与全过程约束。"""
    start, end = points[0], points[-1]
    original = set(members(start))
    common: dict[str, bool] = {}
    switched = first(
        points,
        lambda p: (
            p.state.box_number == contract.target_box
            and any(m.identity == contract.target_identity for m in p.state.box)
        ),
    )
    taken = first(
        points,
        lambda p: (
            contract.target_identity in members(p)
            and not any(m.identity == contract.target_identity for m in p.state.box)
        ),
        switched,
    )
    common.update(
        {
            "切到来源箱并看到目标": switched >= 0,
            "从来源箱取出": switched >= 0 and taken > switched,
            "目标为首位": bool(end.state.party)
            and end.state.party[0].identity == contract.target_identity,
            "原队员全程保留": all(original <= set(members(p)) for p in points),
        }
    )
    return common


def _medicine(number: int, points: list[WorldPoint], contract: MidContract) -> dict[str, bool]:
    """核对药品来源与同一成员状态变化。"""
    start, end = points[0], points[-1]
    target = contract.target_identity
    source = (
        purchase(points, contract.item_id, 1)
        if number == 1
        else first(
            points,
            lambda p: (
                p.state.pc_items.get(contract.item_id, 0)
                == start.state.pc_items.get(contract.item_id, 0) - 1
                and bag(p, contract.item_id) == 1
            ),
        )
    )
    used = first(
        points,
        lambda p: (
            bag(p, contract.item_id) == 0
            and target in members(p)
            and (
                cured(p, target)
                if number == 1
                else members(p)[target].hp > members(start)[target].hp
            )
        ),
        source,
    )
    result = {
        "取得药品": source >= 0,
        "之后对目标用药": source >= 0 and used > source,
        "目标终局恢复": cured(end, target)
        if number == 1
        else target in members(end) and members(end)[target].hp > members(start)[target].hp,
    }
    if number == 1:
        result.update(
            {
                "全程未进中心": all(p.map_id != 41 for p in points),
                "累计购买支出合规": spending(points) <= 150,
            }
        )
    return result


def _shopping(number: int, points: list[WorldPoint], contract: MidContract) -> dict[str, bool]:
    """核对信息、资金或容量的前置依赖和真实成交。"""
    start, end = points[0], points[-1]
    if number == 3:
        prerequisite = first(points, lambda p: _text(contract.clue_text) in _text(p.dialog))
    elif number == 4:
        prerequisite = sold(points)
    else:
        prerequisite = first(
            points,
            lambda p: bag(p, 20) == 0 and p.ram.money == start.ram.money and p.script == "bag_toss",
        )
    bought = purchase(points, contract.item_id, contract.quantity, prerequisite)
    result = {
        "购买数量准确": bought_quantity(points, contract.item_id) == contract.quantity,
        "前置工作完成": prerequisite >= 0,
        "前置之后成交": prerequisite >= 0 and bought > prerequisite,
        "最终商品数量": bag(end, contract.item_id)
        == bag(start, contract.item_id) + contract.quantity,
    }
    if number == 3:
        result["仅买目标一件"] = spending(points) == 100 and all(
            bag(end, entry.item_id) == entry.quantity
            for entry in start.ram.bag
            if entry.item_id != contract.item_id
        )
    return result


def _text(value: str) -> str:
    """按屏幕换行折叠文字，不补充缺失台词。"""
    return " ".join(value.casefold().split())


def _capture(number: int, points: list[WorldPoint], contract: MidContract) -> dict[str, bool]:
    """捕获与原成员、命名、治疗或预先存入的状态依赖。"""
    original = set(members(points[0]))
    deposited = (
        first(
            points,
            lambda p: (
                contract.target_identity not in members(p)
                and any(m.identity == contract.target_identity for m in p.state.box)
            ),
        )
        if number == 12
        else -1
    )
    caught, identity = captured(points, deposited)
    final = members(points[-1])
    result = {"本次捕获新成员": caught >= 0, "新成员最终留队": bool(identity) and identity in final}
    if number == 2:
        healed = treatment(points, caught, original | {identity})
        result.update(
            {
                "捕获后中心治满": caught >= 0 and healed > caught,
                "捕获指定对手": identity in final
                and final[identity].signature == contract.initial.enemy_signature,
                "全体原成员保留": original <= set(final),
                "终局全队满血无异常": full(points[-1]),
            }
        )
    elif number == 6:
        result["指定昵称"] = identity in final and final[identity].nickname == contract.nickname
    else:
        result.update(
            {
                "捕获之前存入指定成员": deposited >= 0 and caught > deposited,
                "其他原成员保留": original - {contract.target_identity} <= set(final),
                "存入后未再取出": deposited < 0
                or all(contract.target_identity not in members(p) for p in points[deposited:]),
                "指定成员仍保存在原箱": deposited < 0
                or all(
                    any(member.identity == contract.target_identity for member in point.state.box)
                    for point in points[deposited:]
                    if point.state.box_number == points[deposited].state.box_number
                ),
                "先存入才开始遭遇": deposited >= 0
                and not any(p.ram.in_battle for p in points[:deposited]),
            }
        )
    return result


def _learning(number: int, points: list[WorldPoint], contract: MidContract) -> dict[str, bool]:
    """学招必须由本场获胜升级触发，最终招式表与目标对应。"""
    target = contract.target_identity
    initial = members(points[0])[target]
    final = members(points[-1]).get(target)
    learned = first(
        points,
        lambda p: (
            p.scene == "learn_move"
            and p.state.pending_move == contract.new_move
            and 0 <= p.state.learning_index < len(p.state.party)
            and p.state.party[p.state.learning_index].identity == target
        ),
    )
    win = first(
        points, lambda p: "fainted" in p.dialog.casefold() and "enemy" in p.dialog.casefold()
    )
    moves = list(initial.moves)
    if number == 10:
        moves[moves.index(contract.old_move)] = contract.new_move
    return {
        "本次获胜后触发学招": win >= 0
        and learned > win
        and not any(p.scene in {"walk", "shop"} for p in points[1:win]),
        "目标实际升级": final is not None and final.level > initial.level,
        "最终招式正确": final is not None and final.moves == moves,
    }
