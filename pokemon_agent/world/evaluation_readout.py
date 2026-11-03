"""从红版 WRAM 采集评测真值；地址与成员布局对应 pokered 的链接符号。"""

from .battle_status import status_abbr, u16
from .interface import Memory
from .interface.domain.evaluation_state import EvaluationState, MemberEvidence
from .screen_text import CHARMAP

PARTY = 0xD16B
PARTY_NICKS = 0xD2B5
BOX = 0xDA96
BOX_NICKS = 0xDE06


def _name(memory: Memory, address: int) -> str:
    """读取十一字节昵称，遇游戏终止符结束。"""
    result = ""
    for offset in range(11):
        value = memory[address + offset]
        if value == 0x50:
            break
        result += CHARMAP.get(value, "")
    return result


def member(memory: Memory, address: int, nickname: int, *, boxed: bool) -> MemberEvidence:
    """读取同构成员核心，等级字段按箱/队伍区分；不修改内存。"""
    species = memory[address]
    determinant = u16(memory, address + 27)
    return MemberEvidence(
        identity=f"{u16(memory, address + 12):04x}:{determinant:04x}",
        signature=f"{species:02x}:{determinant:04x}",
        species=species,
        nickname=_name(memory, nickname),
        level=memory[address + (3 if boxed else 33)],
        hp=u16(memory, address + 1),
        status=status_abbr(memory[address + 4]),
        moves=[memory[address + 8 + index] for index in range(4)],
        experience=sum(memory[address + 14 + index] << (8 * (2 - index)) for index in range(3)),
    )


def read_evaluation(memory: Memory) -> EvaluationState:
    """采集本帧队伍、当前箱和战斗变量；调用方提供已加载的红版内存。"""
    enemy = 0xCFE5
    return EvaluationState(
        party=[
            member(memory, PARTY + i * 44, PARTY_NICKS + i * 11, boxed=False)
            for i in range(min(memory[0xD163], 6))
        ],
        box_number=(memory[0xD5A0] & 0x7F) + 1,
        box=[
            member(memory, BOX + i * 33, BOX_NICKS + i * 11, boxed=True)
            for i in range(min(memory[0xDA80], 20))
        ],
        pc_items={
            memory[0xD53B + i * 2]: memory[0xD53C + i * 2] for i in range(min(memory[0xD53A], 50))
        },
        active_index=memory[0xCC2F],
        enemy_signature=f"{memory[enemy]:02x}:{u16(memory, enemy + 12):04x}",
        battle_kind=memory[0xD057],
        pending_move=memory[0xD0E0],
        learning_index=memory[0xCF92],
    )
