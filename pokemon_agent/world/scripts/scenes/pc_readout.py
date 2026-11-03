"""PC 的只读布局与成员/道具视图；不执行菜单操作。"""

from ...interface import BagEntry, BoxEntry, Memory, PcView
from ...items import item_name
from ...ram import NAME_LENGTH
from .common import bag, nick, party

W_NUM_BOX_ITEMS = 0xD53A

PC_ITEM_CAPACITY = 50

BAG_CAPACITY = 20

W_BOX_COUNT = 0xDA80

W_BOX_MONS = 0xDA96

BOX_MON_SIZE = 33

BOX_MON_LEVEL = 3

W_BOX_MON_NICKS = 0xDE06

BOX_CAPACITY = 20

W_CURRENT_BOX_NUM = 0xD5A0

BOX_NUM_MASK = 0x7F

PARTY_CAPACITY = 6


def pc_view(mem: Memory) -> PcView:
    """这一帧的 PC 视图。"""
    return PcView(
        items=[BagEntry(name=item_name(i), quantity=q) for i, q in _pc_items(mem)],
        bag=bag(mem),
        box=_box(mem),
        box_number=(mem[W_CURRENT_BOX_NUM] & BOX_NUM_MASK) + 1,
        party=party(mem),
    )


def _pc_items(mem: Memory) -> list[tuple[int, int]]:
    items: list[tuple[int, int]] = []
    for i in range(min(mem[W_NUM_BOX_ITEMS], PC_ITEM_CAPACITY)):
        item = mem[W_NUM_BOX_ITEMS + 1 + 2 * i]
        if item == 0xFF:
            break
        items.append((item, mem[W_NUM_BOX_ITEMS + 2 + 2 * i]))
    return items


def _pc_count(mem: Memory, item: int) -> int:
    return sum(q for i, q in _pc_items(mem) if i == item)


def _box(mem: Memory) -> list[BoxEntry]:
    return [
        BoxEntry(
            name=nick(mem, W_BOX_MON_NICKS + i * NAME_LENGTH),
            level=mem[W_BOX_MONS + i * BOX_MON_SIZE + BOX_MON_LEVEL],
        )
        for i in range(min(mem[W_BOX_COUNT], BOX_CAPACITY))
    ]
