"""只读评测真值：跨操作身份、当前箱、招式与战斗上下文；不作为规划输入。"""

from pydantic import BaseModel, Field


class MemberEvidence(BaseModel):
    """身份由原训练家编号与 DV 组成；调用方须排除同身份碰撞。"""

    identity: str
    species: int
    nickname: str
    level: int
    hp: int
    status: str
    moves: list[int]
    experience: int
    signature: str


class EvaluationState(BaseModel):
    """承诺记录本帧真实状态，不推断操作成功；箱切换期间的缓存按当前箱读。"""

    party: list[MemberEvidence]
    box_number: int = Field(ge=1, le=128)
    box: list[MemberEvidence]
    pc_items: dict[int, int]
    active_index: int
    enemy_signature: str
    battle_kind: int
    pending_move: int
    learning_index: int
