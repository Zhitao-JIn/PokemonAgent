"""起点条件检查；运行时只使用世界公开的 RAM 读数与 task 观测。"""

import re

from evals.agent_goal_run.dataset.schemas import EvalSample
from evals.dataset.errors import DatasetError
from pokemon_agent.world import FrameObservation, RamReadout, TaskScene
from pokemon_agent.world.interface.domain.takeover_view import BattleMenuView

PREFLIGHT_CHECK_IDS = frozenset(
    {
        "party_healed",
        "shop_cancelled",
        "walk_to_pallet",
        "heal_buy_return",
        "catch_then_heal",
        "customer_hint_purchase",
        "cure_poison_budget",
        "leave_pallet_town",
    }
)

POKE_BALL = 4
POTION = 20
PARCEL = 70


def _validate_composition_start(
    sample: EvalSample,
    ram: RamReadout | None,
    observation: FrameObservation | None,
) -> None:
    """核新组合样本的冻结真值；缺读数或差异必须阻止执行。"""
    expected = sample.mechanical_contract
    assert expected is not None
    if ram is None or ram.evaluation is None or observation is None or observation.place is None:
        raise DatasetError(f"{sample.sample_id}：起点缺完整评测真值")
    state = ram.evaluation
    mismatch = [
        field
        for field in ("party", "box_number", "box", "pc_items", "battle_kind")
        if getattr(state, field) != getattr(expected.initial, field)
    ]
    if (
        ram.money != expected.money
        or {item.item_id: item.quantity for item in ram.bag} != expected.bag
    ):
        mismatch.append("money/bag")
    if observation.place.map_id != expected.map_id or observation.scene.value != expected.scene:
        mismatch.append("map/scene")
    if mismatch:
        raise DatasetError(f"{sample.sample_id}：冻结起点不符：{mismatch}")


def validate_start(
    sample: EvalSample, ram: RamReadout | None, observation: FrameObservation | None = None
) -> None:
    """拒绝不满足样本起点契约的真实世界状态。"""
    if sample.mechanical_contract is not None:
        _validate_composition_start(sample, ram, observation)
    _validate_local_start(sample, ram, observation)
    _validate_treatment_start(sample, ram, observation)
    _validate_route_start(sample, ram, observation)


def _validate_local_start(
    sample: EvalSample, ram: RamReadout | None, observation: FrameObservation | None
) -> None:
    """核本组起点的固定前提，不合格时显式抛出 DatasetError。"""
    check_id = sample.check_id
    place = observation.place if observation is not None else None
    if check_id == "party_healed" and (
        ram is None or not ram.party or not any(0 < mon.hp < mon.max_hp for mon in ram.party)
    ):
        raise DatasetError(f"{sample.sample_id}：治疗起点必须至少有一只存活且受伤的宝可梦")
    if check_id == "shop_cancelled" and (
        ram is None
        or observation is None
        or observation.scene is not TaskScene.SHOP_ITEMS
        or ram.decoded.options != ["YES", "NO"]
    ):
        raise DatasetError(f"{sample.sample_id}：取消购买起点必须在商店购买确认 YES/NO")
    if check_id == "walk_to_pallet" and (
        ram is None
        or observation is None
        or place is None
        or place.map_id != 1
        or observation.scene is not TaskScene.WALK
        or ram.in_battle
        or len(ram.party) != 2
        or any(mon.hp <= 0 for mon in ram.party)
    ):
        raise DatasetError(f"{sample.sample_id}：步行起点须在地图 1 行走，且队伍两只全员存活")


def _validate_treatment_start(
    sample: EvalSample, ram: RamReadout | None, observation: FrameObservation | None
) -> None:
    """核本组起点的固定前提，不合格时显式抛出 DatasetError。"""
    check_id = sample.check_id
    place = observation.place if observation is not None else None
    if check_id == "heal_buy_return" and (
        ram is None
        or observation is None
        or place is None
        or place.map_id != 1
        or observation.scene is not TaskScene.WALK
        or not ram.party
        or not 0 < ram.party[0].hp < ram.party[0].max_hp
        or _quantity(ram, POKE_BALL) != 4
        or ram.money != 2000
    ):
        raise DatasetError(f"{sample.sample_id}：治疗购买起点的地图、首只 HP、精灵球或金钱不符")
    if check_id == "catch_then_heal":
        battle = observation.takeover if observation is not None else None
        if (
            ram is None
            or observation is None
            or not ram.in_battle
            or observation.scene is not TaskScene.BATTLE_MENU
            or not isinstance(battle, BattleMenuView)
            or battle.trainer
            or not ram.party
            or not 0 < ram.party[0].hp < ram.party[0].max_hp
            or battle.mine.hp != ram.party[0].hp
            or battle.mine.max_hp != ram.party[0].max_hp
            or not _decoded_hp_matches(observation, ram.party[0].hp, ram.party[0].max_hp)
            or _quantity(ram, POKE_BALL) < 1
        ):
            raise DatasetError(f"{sample.sample_id}：抓捕起点须为野生战斗，己方受伤读数一致且有球")


def _validate_route_start(
    sample: EvalSample, ram: RamReadout | None, observation: FrameObservation | None
) -> None:
    """核本组起点的固定前提，不合格时显式抛出 DatasetError。"""
    check_id = sample.check_id
    place = observation.place if observation is not None else None
    if check_id == "customer_hint_purchase" and (
        ram is None
        or place is None
        or place.map_id != 42
        or ram.money != 3000
        or _quantity(ram, PARCEL) != 0
    ):
        raise DatasetError(f"{sample.sample_id}：商店起点须在地图 42、钱 3000 且没有包裹")
    if check_id == "cure_poison_budget" and (
        ram is None
        or place is None
        or place.map_id != 1
        or len(ram.party) < 2
        or ram.party[1].status != "PSN"
        or ram.money != 2000
        or _quantity(ram, POTION) < 1
    ):
        raise DatasetError(
            f"{sample.sample_id}：中毒起点须在地图 1、第二只中毒、钱 2000 且有 POTION"
        )
    if check_id == "leave_pallet_town" and (
        ram is None
        or observation is None
        or place is None
        or place.map_id != 38
        or observation.scene is not TaskScene.WALK
        or ram.in_battle
        or ram.party
        or ram.bag
        or ram.money != 3000
    ):
        raise DatasetError(
            f"{sample.sample_id}：长期起点须在卧室地图 38 行走，未战斗、队伍与背包为空、钱 3000"
        )


def validate_parcel_start(
    sample: EvalSample,
    ram: RamReadout | None,
    observation: FrameObservation | None = None,
    event_flags: int | None = None,
) -> None:
    """校验包裹托付样本的商店起点，不自动注册为通用预检。"""
    place = observation.place if observation is not None else None
    dialog = ram.decoded.dialog_text if ram is not None else ""
    prompt_visible = "Will you take it to him?" in dialog or (
        observation is not None and observation.scene is TaskScene.SHOP and bool(dialog)
    )
    if (
        ram is None
        or observation is None
        or place is None
        or place.map_id != 42
        or ram.bag
        or len(ram.party) != 1
        or ram.money != 3000
        or event_flags is None
        or event_flags != 0
        or not prompt_visible
    ):
        raise DatasetError(
            f"{sample.sample_id}：包裹托付起点须在地图 42、背包为空、队伍一只、钱 3000、"
            "D74E 为 0 且在店员对话中"
        )


def _quantity(ram: RamReadout, item_id: int) -> int:
    return sum(item.quantity for item in ram.bag if item.item_id == item_id)


def _decoded_hp_matches(observation: FrameObservation, hp: int, max_hp: int) -> bool:
    """Require a screen-decoded HP fraction matching the first party member."""
    fractions = re.findall(r"(?<!\d)(\d+)\s*/\s*(\d+)(?!\d)", observation.facts.screen)
    return (str(hp), str(max_hp)) in fractions


__all__ = ["PREFLIGHT_CHECK_IDS", "validate_start", "validate_parcel_start"]
