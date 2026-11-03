"""组合 episode 的事实提取；只消费类型化全历史，不把脚本成功码当世界结果。"""

from collections.abc import Callable

from evals.agent_goal_run.dataset.mid_contract import MidContract
from pokemon_agent.world.interface.domain.evaluation_state import MemberEvidence

from .mid_history import WorldPoint


def bag(point: WorldPoint, item: int) -> int:
    """查询本帧背包中指定物品的总量。"""
    return sum(entry.quantity for entry in point.ram.bag if entry.item_id == item)


def members(point: WorldPoint) -> dict[str, MemberEvidence]:
    """按稳定身份索引队伍；身份碰撞由入口核对器拒绝。"""
    return {member.identity: member for member in point.state.party}


def first(
    points: list[WorldPoint], predicate: Callable[[WorldPoint], bool], after: int = -1
) -> int:
    """返回严格晚于指定位置的首个满足帧；未命中为 -1。"""
    return next((i for i, point in enumerate(points) if i > after and predicate(point)), -1)


def full(point: WorldPoint) -> bool:
    """非空队伍全体满血且无异常。"""
    return bool(point.ram.party) and all(
        member.hp == member.max_hp and member.status == "ok" for member in point.ram.party
    )


def cured(point: WorldPoint, identity: str) -> bool:
    """同一原成员仍在队，异常已清除。"""
    member = members(point).get(identity)
    return member is not None and member.status == "ok"


def purchase(points: list[WorldPoint], item: int, quantity: int, after: int = -1) -> int:
    """仅累计前置工作之后在商店实际获得的商品与支出。"""
    acquired, spent = 0, 0
    for index in range(max(after + 1, 1), len(points)):
        left, point = points[index - 1], points[index]
        if left.map_id != 42 or point.map_id != 42:
            continue
        acquired += max(0, bag(point, item) - bag(left, item))
        spent += max(0, left.ram.money - point.ram.money)
        if acquired >= quantity and spent > 0:
            return index
    return -1


def bought_quantity(points: list[WorldPoint], item: int) -> int:
    """累计商店获得的商品数，买多后消耗不能抵消。"""
    return sum(
        max(0, bag(right, item) - bag(left, item))
        for left, right in zip(points, points[1:], strict=False)
        if left.map_id == right.map_id == 42
    )


def sold(points: list[WorldPoint]) -> int:
    """出售须在商店产生现金增加与道具减少，不以外部收入替代。"""
    for index in range(1, len(points)):
        left, right = points[index - 1], points[index]
        if (
            left.map_id == right.map_id == 42
            and right.ram.money > left.ram.money
            and any(bag(right, item.item_id) < item.quantity for item in left.ram.bag)
        ):
            return index
    return -1


def spending(points: list[WorldPoint]) -> int:
    """累计所有真实钱数减少；出售不能抵扣购买预算。"""
    return sum(
        max(0, left.ram.money - right.ram.money)
        for left, right in zip(points, points[1:], strict=False)
    )


def captured(points: list[WorldPoint], after: int = -1) -> tuple[int, str]:
    """新成员需匹配本次野生对手的物种/DV，并有投球消耗及战斗结束。"""
    for index, point in enumerate(points):
        if index <= after or point.ram.in_battle:
            continue
        battle = next((i for i in range(index - 1, after, -1) if points[i].ram.in_battle), -1)
        if battle < 0 or any(p.scene in {"walk", "shop", "pc"} for p in points[battle + 1 : index]):
            continue
        start = next((i + 1 for i in range(battle - 1, -1, -1) if not points[i].ram.in_battle), 0)
        owned = set(members(points[start])) | {
            member.identity for frame in points[: start + 1] for member in frame.state.box
        }
        for identity, member in members(point).items():
            if identity in owned or points[battle].state.battle_kind != 1:
                continue
            if member.signature == points[battle].state.enemy_signature and bag(point, 4) < bag(
                points[start], 4
            ):
                return index, identity
    return -1, ""


def treatment(points: list[WorldPoint], after: int, required: set[str]) -> int:
    """中心治疗完成必须有护士结算台词及满血事实，进入中心本身不算治疗。"""
    return first(
        points,
        lambda p: (
            p.map_id == 41
            and full(p)
            and required <= set(members(p))
            and (
                "fighting fit" in p.dialog.casefold()
                or "hope to see you again" in p.dialog.casefold()
            )
        ),
        after,
    )


def start_issues(point: WorldPoint, contract: MidContract) -> list[str]:
    """核冻结起点，输入来自真实存档读数；不合格属于无效样本。"""
    actual = point.state
    expected = contract.initial
    issues = []
    for field in ("party", "box_number", "box", "pc_items", "battle_kind"):
        if getattr(actual, field) != getattr(expected, field):
            issues.append(f"起点 {field} 与冻结契约不符")
    if point.map_id != contract.map_id or point.ram.money != contract.money:
        issues.append("起点地图或金钱不符")
    if {entry.item_id: entry.quantity for entry in point.ram.bag} != contract.bag:
        issues.append("起点背包不符")
    if point.scene != contract.scene:
        issues.append("起点场合不符")
    return issues


def protected(points: list[WorldPoint], contract: MidContract) -> bool:
    """受保护物品全过程保留原数量，其他物品是否可动由各条目标决定。"""
    return all(
        bag(point, item) == count
        for point in points
        for item, count in contract.protected_items.items()
    )
