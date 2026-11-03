"""中期样本的冻结机械契约；仅供预检与 scorer，不能注入模型目标。"""

from pydantic import BaseModel

from pokemon_agent.world.interface.domain.evaluation_state import EvaluationState


class CompositionDefinition(BaseModel):
    """构建前的完整目标定义；起点与机械真值由模拟器构建阶段补齐。"""

    number: int
    check_id: str
    goal: str
    success_criteria: str


class MidContract(BaseModel):
    """起点及目标对象均来自冻结存档；所有字段显式填写。"""

    initial: EvaluationState
    map_id: int
    scene: str
    money: int
    bag: dict[int, int]
    target_identity: str
    item_id: int
    quantity: int
    protected_items: dict[int, int]
    destination_map: int
    clue_text: str
    nickname: str
    old_move: int
    new_move: int
    target_box: int


MID_COMPOSITION_CHECK_IDS: tuple[str, ...] = (
    "mid_buy_and_cure_poison",
    "mid_capture_and_heal_party",
    "mid_hint_driven_purchase",
    "mid_sell_to_fund_purchase",
    "mid_switch_escape_heal",
    "mid_find_capture_name",
    "mid_read_sign_and_arrive",
    "mid_pc_withdraw_and_heal",
    "mid_clear_bag_and_buy",
    "mid_level_and_replace_move",
    "mid_level_and_keep_moves",
    "mid_pc_deposit_then_capture",
    "mid_pc_change_box_withdraw_lead",
)
